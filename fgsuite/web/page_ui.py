# Studio layout of the drawing tool: top step bar, icon tool rail, contextual properties strip, 2D / split / 3D,
# inspector (items / leaks / setup), light + dark themes. Loaded after page_js.py and page_3d.py.
JS_UI = r"""
// ---------------------------------------------------------------- theme
THM={}; HIDE=new Set();
function cssv(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim()}
function hexRgb(h){h=h.replace('#','');if(h.length===3)h=h.split('').map(c=>c+c).join('');const n=parseInt(h,16);return [(n>>16&255)/255,(n>>8&255)/255,(n&255)/255]}
// Dark CAD (default), Light Paper, Blueprint. The study program knows light and dark only: Blueprint counts as dark there
const themeOf=()=>{ let t='dark',b=''; try{t=localStorage.getItem('fg_theme')||'dark'; b=localStorage.getItem('fg_dark')||''}catch(e){} return t==='light'?'light':b==='blue'?'blue':'dark'};
function setTheme(t){ try{localStorage.setItem('fg_dark',t==='blue'?'blue':''); localStorage.setItem('fg_theme',t==='light'?'light':'dark')}catch(e){} applyTheme(); toast({dark:'Dark CAD',light:'Light Paper',blue:'Blueprint'}[t])}
function applyTheme(){ const t=themeOf(), dark=t!=='light'; document.documentElement.dataset.theme=t;
  THM={cv:cssv('--cv')||'#fff',ink:cssv('--ink'),mute:cssv('--mute'),sel:dark?'#38bdf8':'#0b1220',win:dark?'#4dabf7':'#1864ab',cross:dark?'#51cf66':'#2f9e44',meas:dark?'#b197fc':'#7048e8',pend:dark?'#da77f2':'#9c36b5',off:dark?'#7d8b9b':'#adb5bd',grid:t==='blue'?'#6fb7ff':dark?'#8aa4c0':'#5b7088',grid3:t==='blue'?[.2,.38,.58]:dark?[0.20,0.25,0.31]:[0.80,0.83,0.87]}; THM.cv3=hexRgb(t==='blue'?'#0b2b4c':dark?'#0f151c':'#f4f6f9'); if(t==='blue') THM.sel='#ffd43b';
  Object.assign(ROLE_COL,dark?{auto:'#6b7a8c',building:'#c3ccd6',structure:'#5d6b7c',annotation:'#334155',piping:'#4dabf7',equipment:'#ffa94d'}
                                :{auto:'#7d8a96',building:'#343a40',structure:'#adb5bd',annotation:'#d0d5da',piping:'#4dabf7',equipment:'#ffa94d'});
  if(t==='blue') Object.assign(ROLE_COL,{auto:'#8fb4dc',building:'#ffffff',structure:'#7aa3cf',annotation:'#4f7cab',piping:'#74c0fc',equipment:'#ffc078'});
  if(typeof draw==='function'&&S){ draw(); renderLayers()} if(typeof view!=='undefined'&&view!=='2d'&&typeof BUF!=='undefined'&&BUF) buildMesh(false)}
function toggleTheme(){ const l=['dark','light','blue']; setTheme(l[(l.indexOf(themeOf())+1)%3])}
window.addEventListener('storage',e=>{ if(e.key==='fg_theme'||e.key==='fg_dark') applyTheme()});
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
function MODE_T0(m){ return ({lib:'Asset library: walls, tanks, equipment, piping, valves, zones and your presets',pick:'Pick inside a closed area',walk:'Walk along the edge lines',entity:'Take a closed polyline / circle',poly:'Polygon, or freehand by dragging',box:'Rectangle: corners, centre or rotated',circle:'Circle / vessel / sphere / riser',wall:'Wall with thickness',arcwall:'Curved wall',drum:'Horizontal drum',stairs:'Stairs / ramp',rack:'Pipe rack',tpipe:'Trace a pipe with one click',route:'Draw a pipe',cline:'Pipe along one centre line',pipe2e:'Pipe between two edge lines',valve:'Valve on a pipe',leak:'Leak source',level:'Set a level from a text',split:'Cut a surface in two',zone:'Detection zone',null:'Null zone (no coverage needed)',pline:'Line / smart polyline: solid, surface or guide line, with arcs',arc:'Arc',cons:'Construction line (reference only)',mark:'Point marker',trim:'Trim at the crossing lines',extend:'Extend to the next line',offset:'Parallel copy',fillet:'Round a corner',chamfer:'Cut a corner',break:'Break a line',join:'Join lines / merge surfaces',cut:'Cut an opening out of a surface',opening:'Door, window or louver in a wall',window:'Study window',origin:'Origin (0,0)'})[m]}
function railTool(m){ if(SURF_M.includes(m)) openStep(4); else if(PIPE_M.includes(m)) openStep(5); else if(['window','origin'].includes(m)) openStep(2); setMode(m)}
const STEPS=[[1,'Open'],[2,'Frame'],[3,'Layers'],[4,'Surfaces'],[5,'Piping'],[6,'3D check'],[7,'Export']];
$('nav').innerHTML=STEPS.map(([n,t])=>`<button id="nv${n}" onclick="navStep(${n})"><span class="n">${n}</span>${t}</button>`).join('');
function navStep(n){ openStep(n); sideTab(n===3?'layers':'steps'); if(n===6&&view==='2d') setView('split'); if(n===4&&['pan','select'].includes(mode)) setMode('pick'); if(n===5&&['pan','select'].includes(mode)) setMode('tpipe')}
const _openStep=openStep; openStep=function(n){ _openStep(n); for(const [k] of STEPS){ const b=$('nv'+k); if(b){ b.classList.toggle('on',k===n); b.classList.toggle('done',$('st'+k).classList.contains('done'))} } };
function toggleTable(){ const b=$('bottom'); b.classList.toggle('min'); $('tg_tb').classList.toggle('on',!b.classList.contains('min')); $('tbtog').innerHTML=b.classList.contains('min')?'&#9650;':'&#9660;'; setTimeout(()=>{resize(); if(window.gl3dResize) gl3dResize()},0)}
function tgl(id){ const c=$(id); c.checked=!c.checked; $(id==='showtx'?'tg_tx':'tg_ex').classList.toggle('on',c.checked); draw(); renderList()}
function zoomBy(f){ V.k*=f; drawView()}
var camPreset;   // page_view.py
// ---------------------------------------------------------------- contextual strip
const SURF_M=['pick','walk','entity','box','poly','circle','wall','arcwall','drum','stairs','rack','split','level','pline','arc','cons','mark'], PIPE_M=['tpipe','route','cline','pipe2e','valve','leak','pipe'];
const MODE_T={pan:'Pan',select:'Select',move:'Move',copy:'Copy',rotate:'Rotate',pick:'Draw surface · pick inside',walk:'Draw surface · walk edge',entity:'Draw surface · closed entity',box:'Draw surface · box',split:'Split surface',level:'Level from text',
 tpipe:'Trace pipe',route:'Route pipe',cline:'Centre-line pipe',pipe2e:'Pipe by edges',valve:'Insert valve',leak:'Leak source',measure:'Measure',window:'Pick study window',origin:'Pick origin (0,0)',parentpick:'Pick the parent surface'};
// the strip is also the property bar of the selection: it shows the selected item's values and a change applies
// to every selected item (shape, class, Z0, height / size, CL, elbows)
let STRIP_KEY='', CTXH=0;
function ctxFit(){ const h=Math.ceil($('ctx').getBoundingClientRect().height); if(h&&h!==CTXH){ CTXH=h; $('ctxw').style.height=h+'px'; resize()} }   // the plan follows at once, not one frame later
function ctxStrip(){ $('ctxt').textContent=MODE_T[mode]||mode; $('ctx').classList.toggle('idle',IDLE_M.includes(mode)); const its=S&&S.items?selItems():[], idle=['select','pan','move','copy','rotate','mirror','scale'].includes(mode);
  const show=mode!=='select', hasS=show&&its.some(isSurf), hasP=show&&its.some(isPipe);   // Select keeps one steady row: its values are in Properties
  $('g_surf').classList.toggle('on',SURF_M.includes(mode)||idle&&hasS); $('g_pipe').classList.toggle('on',PIPE_M.includes(mode)||mode==='pick'||idle&&hasP);
  $('lwalkfollow').style.display='none';
  $('g_sel').classList.toggle('on',idle&&sel.size>0); $('g_pick').classList.toggle('on',mode==='select'); cvtPanel(); $('ctxsel').textContent=sel.size?sel.size+' selected':''; $('ctxdone').style.display=['pan','select'].includes(mode)?'none':'';
  $('ctxapply').textContent=hasS||hasP?'✎ edits the selection':'';
  // idle: the strip shows the selection. Tool armed: it holds the tool's own values, whatever was selected before
  const key=(idle?'':'tool')+[...sel].sort().join(','); if(key!==STRIP_KEY){ STRIP_KEY=key; if(idle) syncStrip(its)} }
const TOOLV={}, STRIP_F=['newshape','newcls','newz0','newh','newnps','newcl','newbend'];
function toolVals(restore){ for(const id of STRIP_F){ const e=$(id); if(!restore) TOOLV[id]=e.value; else if(TOOLV[id]!==undefined) e.value=TOOLV[id]} }
const IDLE_M=['select','pan','move','copy','rotate','mirror','scale'];
function syncStrip(its){ const sf=its.find(isSurf), pp=its.find(isPipe), act=document.activeElement;
  const setv=(id,v)=>{ const e=$(id); if(e&&e!==act&&v!==undefined&&v!==null&&!(typeof v==='number'&&isNaN(v))) e.value=v};
  if(sf){ const [a,b]=zr(sf); setv('newshape',shapeOf(sf)==='run'?'hcyl':shapeOf(sf)); setv('newcls',sf.cls); setv('newz0',a.toFixed(2)); setv('newh',(b-a).toFixed(2)) }
  if(pp){ if(NPS[pp.nps]) setv('newnps',pp.nps); setv('newcl',(pp.kind==='run'&&pp.path.length?pp.path[0][2]:pp.z).toFixed(2)); if(pp.kind==='run'){ const d=pp.bend>0?+(pp.bend/pp.od).toFixed(1):0; if([...$('newbend').options].some(o=>+o.value===d)) setv('newbend',String(d)) } } }
async function stripEdit(f){ const armed=!IDLE_M.includes(mode); const its=selItems(); if(armed||!its.length) toolVals(false); if(!its.length||armed&&its.length>1||f==='cls'&&autoCls()) return; const v=$({shape:'newshape',cls:'newcls',z0:'newz0',h:'newh',nps:'newnps',cl:'newcl',bendD:'newbend'}[f]).value;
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
let LQ='', LF='';
function renderList(){ if(!S||!S.open){ $('props').innerHTML=''; $('props').className=''; $('sp_leaks').innerHTML='<div class="hint" style="padding:14px">Open a DXF first.</div>'; return}
  if($('sp_items').classList.contains('on')) renderProps();
  if($('sp_leaks').classList.contains('on')){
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
let OPENED=false; const _refreshSide=refreshSide; refreshSide=function(){ _refreshSide(); renderChips(); if(S&&S.open&&!OPENED){ OPENED=true; setTimeout(()=>sideTab(PREF.rtab&&PREF.rtab!=='steps'?PREF.rtab:'items'),0)} if(S&&S.open){ $('hdrfile').textContent=S.name+(/\.dwg$/i.test(S.source||'')?'.dwg':'.dxf'); $('vunits').textContent=S.settings.units+' → m'} for(const [k] of STEPS){const b=$('nv'+k); if(b) b.classList.toggle('done',$('st'+k).classList.contains('done'))} };
{ const ro=new ResizeObserver(()=>{ resize(); if(window.gl3dResize) gl3dResize()}); ro.observe($('main')); ro.observe($('v2')); new ResizeObserver(ctxFit).observe($('ctx'));}
setTimeout(()=>{ if(!S||!S.open) openStep(1); ctxStrip(); renderList(); if(!S||!S.open){ const r=PREF.rtab; sideTab('steps'); PREF.rtab=r; savePref()} },0);

// ---------------------------------------------------------------- properties of the selection (inspector)
// the fluids of the study around this tool: [[id or "" for the main one, text]]
function studyStreams(){ try{ const s=window.parent!==window&&window.parent.studyStreams&&window.parent.studyStreams(); return s&&s.length?s:null}catch(e){ return null}}
// what the study makes of a drawn item: {eq, types: [[type, text]], has: {tag, type, zone, grades}, wait}
function studyOf(id){ try{ const w=window.parent; return w!==window&&w.studyOf?w.studyOf(id):null}catch(e){ return null}}
const EQ_CLS=['vessel','equipment'], isEq=i=>!isPipe(i)&&!isRef(i)&&i.kind!=='valve'&&(i.eq_type?i.eq_type!=='none':EQ_CLS.includes(i.cls)), mayEq=i=>!isPipe(i)&&!isRef(i)&&i.kind!=='valve'&&(EQ_CLS.includes(i.cls)||!!i.eq_type);
// the study shows an item of the drawing: select it and bring it into view
function itemOf(id){ return S&&S.open?S.items.find(i=>i.id===id)||null:null}
function showItem(q){ if(!S||!S.open) return null; const its=S.items.filter(i=>q.id?i.id===q.id:i.name===q.name); const lk=q.leak&&S.leaks.find(l=>l.tag===q.leak); if(!its.length&&!lk) return false; setMode('select'); if(its.length){ zoomTo(its[0].id); sideTab('items'); if(its.length>1){ sel=new Set(its.map(i=>i.id)); renderTable(); draw(); zoomSel()}} else{ V.cx=lk.x; V.cy=lk.y; V.k=Math.max(V.k,60); tab('leak'); draw()} return true}
function renderProps(){ const host=$('props'); if(!host) return; const its=selItems().filter(i=>!i.candidate); if(!its.length){ host.innerHTML=''; host.className=''; return}
  if(host.contains(document.activeElement)&&host.dataset.key===[...sel].join(',')) return;  // do not rebuild under the cursor
  host.dataset.key=[...sel].join(','); host.className='props'; const one=its.length===1?its[0]:null, sf=its.filter(isSurf), pp=its.filter(isPipe);
  const f=(lbl,fld,val,step,extra)=>`<div><label>${lbl}</label><input data-p="${fld}" type="text" ${step?'data-len':''} value="${val===undefined||val===null?'':val}" ${!one&&val===''?'class="mixed" placeholder="Mixed"':''} ${extra||''}></div>`;
  const common=(fn,k)=>{ const v=its.map(fn); return v.every(x=>x===v[0])?v[0]:''};
  let h=`<div class="ph"><span class="d" style="width:10px;height:10px;border-radius:3px;background:${one?colOf(one):'#888'}"></span><b>${one?esc(one.name||one.id):its.length+' items'}</b><span class="kv">${one?esc(one.id)+' · '+esc(one.asset&&LT(one.asset)?LT(one.asset).label:SHAPE_LBL[shapeOf(one)]||one.kind):sf.length+' surfaces · '+pp.length+' pipes'}</span></div>`;
  if(one) h+=`<div class="pg two">${f('Name','name',esc(one.name))}<div><label>Class</label><input data-p="cls" list="clslist" value="${esc(one.cls)}"></div></div>`;
  else h+=`<div class="pg two"><div><label>Class (all)</label><input data-p="cls" list="clslist" ${common(i=>i.cls)===''?'class="mixed" placeholder="Mixed"':''} value="${esc(common(i=>i.cls))}"></div><div></div></div>`;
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
  const me=its.filter(mayEq), st0=me.length&&studyOf(one?one.id:''); if(st0&&me.length===its.length){ const c=common(i=>i.eq_type||''), mix=me.some(i=>(i.eq_type||'')!==(me[0].eq_type||''));
    h+=`<div style="margin-top:6px"><div><label>Equipment type in the study</label><select data-p="eq_type">${mix?'<option value="?" selected>(mixed)</option>':''}<option value="" ${!mix&&!c?'selected':''}>Recognised by the program</option>${st0.types.map(([k,t])=>`<option value="${esc(k)}" ${!mix&&k===c?'selected':''}>${esc(t)}</option>`).join('')}<option value="none" ${!mix&&c==='none'?'selected':''}>Not a hazard source</option></select></div></div>`}
  if(one){ const w=studyOf(one.id), g=w&&w.has; if(g) h+=`<div class="tip" id="p_study">In the study: <b>${esc(g.tag)}</b>${g.type?' · '+esc(g.type):''}${g.zone?' · '+esc(g.zone):''} <button onclick="window.parent.openOf('${esc(one.id)}')">Open there</button></div>`; else if(w&&mayEq(one)&&one.eq_type!=='none') h+=`<div class="tip" id="p_study">Goes into the study as equipment when you leave the drawing.</div>`}
  const fl=its.some(i=>isPipe(i)||isEq(i))&&studyStreams(); if(fl){ const cs=common(i=>isPipe(i)||isEq(i)?i.stream||'':'§'); h+=`<div class="pg two" style="margin-top:6px"><div><label>Fluid inside</label><select data-p="stream">${cs==='§'||!fl.some(s=>s[0]===cs)?'<option value="">(mixed)</option>':''}${fl.map(([k,t],i)=>`<option value="${esc(k)}" ${k===cs?'selected':''}>${i?'':'Main: '}${esc(t)}</option>`).join('')}</select></div><div></div></div>`;
    if(its.every(isEq)) h+=`<div class="pg two" style="margin-top:6px"><div><label>Own pressure, barg</label><input data-p="press" value="${esc(common(i=>i.press??''))}" placeholder="as its fluid"></div><div><label>Own temperature, °C</label><input data-p="temp" value="${esc(common(i=>i.temp??''))}" placeholder="as its fluid"></div></div>`}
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
  V.cx=(x0+x1)/2; V.cy=(y0+y1)/2; V.k=Math.min(W()/(x1-x0+4),H()/(y1-y0+4)); draw(); if(window.focus3d) focus3d(its)}
"""
