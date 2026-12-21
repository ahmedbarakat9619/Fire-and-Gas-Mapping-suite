# Drawing engine of the plan / 3D views: one place for the tool state, the aimed point (snaps, ortho, polar, tracking,
# typed values), the number panel, the shape tools, the pointer and the keyboard. Loaded after page_js / page_3d /
# page_ui; it replaces curPt / requestSnap / setMode of page_js.
#
# States: Idle (select / pan) -> Armed (tool chosen, no point) -> Active (points given) -> Preview (can be finished)
#         -> commit (item added, tool stays armed) or cancel. Every tool goes through toolClick / finishTool / cancelTool.
JS_DRAW = r"""
// ================================================================ settings (all tolerances in one place, screen pixels)
const TOL={snap:12,snapStay:16,grab:9,close:10,polar:9,track:7,click:4,dwell:260};
const PREF=Object.assign({ortho:false,polar:0,grid:false,gridStep:0.5,track:true,under:1,cad:false,kinds:{end:1,int:1,mid:1,cen:1,quad:1,perp:1,near:1,own:1},opt:{},plane:'level'},(()=>{try{return JSON.parse(localStorage.getItem('fg_draw')||'{}')}catch(e){return {}}})());
function savePref(){ try{localStorage.setItem('fg_draw',JSON.stringify(PREF))}catch(e){} if(window.statusBar) statusBar()}
$('ortho').checked=PREF.ortho;

// ---------------------------------------------------------------- numbers: 2500mm, 2.5m, 2,5, 8ft, 8'6", ٢٫٥ (same rules as core/numbers.py)
const UNITF={mm:.001,cm:.01,dm:.1,m:1,in:.0254,'"':.0254,ft:.3048,"'":.3048,yd:.9144,'مم':.001,'سم':.01,'م':1};
function normNum(t){ return String(t).replace(/[٠-٩]/g,c=>c.charCodeAt(0)-0x660).replace(/[۰-۹]/g,c=>c.charCodeAt(0)-0x6F0).replace(/٫/g,'.').replace(/٬/g,'').replace(/[−–]/g,'-').trim()}
function toNum(t){ t=normNum(t).replace(/\s/g,''); if(!/^[+\-]?[\d.,]*\d[\d.,]*$/.test(t)) return NaN; const c=(t.match(/,/g)||[]).length,d=(t.match(/\./g)||[]).length;
  if(c&&d) t=t.lastIndexOf('.')>t.lastIndexOf(',')?t.replace(/,/g,''):t.replace(/\./g,'').replace(',','.'); else if(c>1) t=t.replace(/,/g,''); else if(d>1) t=t.replace(/\./g,''); else t=t.replace(',','.'); return +t}
function parseLen(t){ t=normNum(t).toLowerCase(); let m=t.match(/^([+\-]?\d+(?:[.,]\d+)?)\s*(?:'|ft)\s*[- ]?\s*(\d+(?:[.,]\d+)?)\s*(?:"|in)?$/);
  if(m){ const f=toNum(m[1]); return (Math.abs(f)*.3048+toNum(m[2])*.0254)*(t[0]==='-'?-1:1)}
  m=t.match(/^([+\-]?[\d.,\s]*\d[\d.,]*|[+\-]?\.\d+)\s*(mm|cm|dm|ft|in|yd|m|مم|سم|م|"|')?$/); return m?toNum(m[1])*UNITF[m[2]||'m']:NaN}
// text number boxes accept units too (a type=number box refuses "2500mm")
for(const id of ['newz0','newh','newcl']){ const e=$(id); e.type='text'; e.inputMode='decimal'; e.style.width='74px'; e.title='metres, or with a unit: 2500mm · 2.5m · 8ft · 2,5';
  e.addEventListener('change',ev=>{ const v=parseLen(e.value); if(isNaN(v)){ ev.stopImmediatePropagation(); toast('"'+e.value+'" is not a length. Use 2.5, 2500mm, 8ft ...',true); e.value=e.dataset.ok||'0'; return} e.value=String(+v.toFixed(4)); e.dataset.ok=e.value; if(window.gl3dDraw) gl3dDraw()},true)}
document.addEventListener('change',e=>{ const t=e.target; if(t.dataset&&t.dataset.len!==undefined){ const v=parseLen(t.value); if(isNaN(v)){ e.stopImmediatePropagation(); toast('"'+t.value+'" is not a length',true); t.value=t.defaultValue} else t.value=String(+v.toFixed(4))}},true);

// ================================================================ the aimed point
let IN3=false, LOCK={}, TRK=[], GUIDES=[], AIM=null, SHIFT=false, dwellT=null;
// screen pixels -> metres for the view the pointer is in
function tolW(px){ if(IN3){ const r=glc.getBoundingClientRect(); return px*2*CAM.dist*Math.tan(FOV/2)/Math.max(r.height,1)} return px*DPR()/V.k}
function snapOn(){ return $('snap').checked&&(SNAP_MODES.includes(mode)||PT||drag&&(drag.grip||drag.zone))}
function lastPt(){ return PT&&PT.pts.length?PT.pts[PT.pts.length-1]:draft.length?draft[draft.length-1]:route.length?route[route.length-1]:xform&&xform.base?(xform.ref&&0||xform.base):null}
const strong=k=>['end','int','mid','cen','quad','perp','org'].includes(k);
// centres / quadrants of the drawing circles and every point of the drawn items (the server knows only the DXF lines)
let CIRC=null;
function circleList(){ if(CIRC&&CIRC.g===G) return CIRC.l; const l=(G&&G.circles)||[]; CIRC={g:G,l}; return l}
function localSnap(w,R){ const K=PREF.kinds; let best=null,bs=1e9; const W8={end:0,int:0,cen:.15,mid:.25,quad:.25,org:.1};
  const add=(kind,x,y)=>{ const d=Math.hypot(x-w[0],y-w[1]); if(d>R) return; const s=d/R+W8[kind]; if(s<bs){bs=s;best={kind,x,y,s}} };
  if(K.cen||K.quad) for(const c of circleList()){ if(Math.abs(c[0]-w[0])>c[2]+R||Math.abs(c[1]-w[1])>c[2]+R) continue; if(K.cen) add('cen',c[0],c[1]); if(K.quad&&c[3]){ add('quad',c[0]+c[2],c[1]);add('quad',c[0]-c[2],c[1]);add('quad',c[0],c[1]+c[2]);add('quad',c[0],c[1]-c[2])} }
  if(K.own&&S) for(const it of S.items){ if(it.candidate||HIDE.has(it.cls)||!it.include||drag&&drag.grip&&drag.grip.it===it||!it.fp||!it.fp.length) continue;
    if(it.kind==='vcyl'||it.kind==='sphere'){ if(Math.hypot(it.x-w[0],it.y-w[1])>it.r+R) continue; if(K.cen) add('cen',it.x,it.y); if(K.quad){ add('quad',it.x+it.r,it.y);add('quad',it.x-it.r,it.y);add('quad',it.x,it.y+it.r);add('quad',it.x,it.y-it.r)} continue}
    const P=it.kind==='run'?it.path:it.kind==='pipe'?[[it.x1,it.y1],[it.x2,it.y2]]:it.fp, closed=it.kind==='prism'||it.kind==='valve';
    for(let i=0;i<P.length;i++){ if(K.end) add('end',P[i][0],P[i][1]); const b=P[i+1]||(closed?P[0]:null); if(b&&K.mid) add('mid',(P[i][0]+b[0])/2,(P[i][1]+b[1])/2)} }
  if(K.end){ const D=PT?PT.pts:draft.length?draft:route; for(const p of D.slice(0,-1)) add('end',p[0],p[1]); add('org',0,0); if(S) for(const z of S.zones||[]) for(const p of [[z.x0,z.y0],[z.x1,z.y0],[z.x1,z.y1],[z.x0,z.y1]]) add('end',p[0],p[1])}
  return best}
requestSnap=function(w){ if(!$('snap').checked||!graph){ snapRes=null; return} snapWant=w; if(snapBusy) return; snapBusy=true; const q=snapWant; snapWant=null;
  const kinds=['end','int','mid','near','perp'].filter(k=>PREF.kinds[k]); const l=lastPt();
  fetch('/api/trace/snap',{method:'POST',body:JSON.stringify({x:q[0],y:q[1],r:tolW(TOL.snap),last:l?[l[0],l[1]]:null,kinds})}).then(r=>r.json()).then(j=>{ snapBusy=false; snapRes=j.snap; if(snapRes) snapRes.at=q; draw(); ov3Later(); if(snapWant) requestSnap(snapWant)}).catch(()=>{snapBusy=false})}
// final position for the raw cursor w: typed values > object snap > tracking / polar / ortho > nearest > grid
function aim(w){ GUIDES=[]; if(!w) return null; const a=lastPt(), R=tolW(TOL.snap);
  const lk=LOCK, has=k=>lk[k]!==undefined; let snap=null;
  if(snapOn()){ const loc=localSnap(w,R); let srv=snapRes&&snapRes.at&&Math.hypot(snapRes.at[0]-w[0],snapRes.at[1]-w[1])<tolW(TOL.snapStay)?snapRes:null;
    if(srv&&Math.hypot(srv.x-w[0],srv.y-w[1])>tolW(TOL.snapStay+4)) srv=null;
    const sv=srv?{kind:srv.kind,x:srv.x,y:srv.y,s:Math.hypot(srv.x-w[0],srv.y-w[1])/R+({end:0,int:0,mid:.25,perp:.4,near:2}[srv.kind]||0)}:null;
    snap=!loc?sv:!sv?loc:(loc.s<=sv.s?loc:sv)}
  let p=[w[0],w[1]], kind='';
  if(snap&&strong(snap.kind)){ p=[snap.x,snap.y]; kind=snap.kind; acquire(p)}
  else { let done=false; const ort=PREF.ortho!==SHIFT, step=ort?90:PREF.polar, pt=tolW(TOL.polar), tr=tolW(TOL.track); let hx=null,hy=null;
    if(PREF.track&&$('snap').checked&&(PT||SNAP_MODES.includes(mode)||drag&&drag.grip)) for(const q of TRK){ if(a&&Math.hypot(q[0]-a[0],q[1]-a[1])<1e-6) continue; if(Math.abs(w[0]-q[0])<tr&&!hx) hx=q; if(Math.abs(w[1]-q[1])<tr&&!hy) hy=q}
    if(a&&step){ const dx=w[0]-a[0],dy=w[1]-a[1],L=Math.hypot(dx,dy); if(L>1e-9){ const k=Math.round(Math.atan2(dy,dx)*180/Math.PI/step)*step, r=k*Math.PI/180, ux=Math.cos(r),uy=Math.sin(r), off=Math.abs(dx*uy-dy*ux);
        if(ort||off<pt){ let t=dx*ux+dy*uy; if(hx&&Math.abs(ux)>1e-6){ t=(hx[0]-a[0])/ux; GUIDES.push([hx,[a[0]+t*ux,a[1]+t*uy]])} else if(hy&&Math.abs(uy)>1e-6){ t=(hy[1]-a[1])/uy; GUIDES.push([hy,[a[0]+t*ux,a[1]+t*uy]])}
          p=[a[0]+t*ux,a[1]+t*uy]; kind=ort?'ortho':'polar'; GUIDES.push([a,p]); done=true} } }
    if(!done&&(hx||hy)){ if(hx){p[0]=hx[0]} if(hy){p[1]=hy[1]} if(hx) GUIDES.push([hx,p]); if(hy) GUIDES.push([hy,p]); kind='track'; done=true}
    if(!done&&snap&&snap.kind==='near'){ p=[snap.x,snap.y]; kind='near'; done=true}
    if(!done&&PREF.grid&&(PT||SNAP_MODES.includes(mode)||drag&&(drag.grip||drag.zone))){ const g=PREF.gridStep; p=[Math.round(w[0]/g)*g,Math.round(w[1]/g)*g]; kind='grid'} }
  // typed values win over everything
  if(!a){ if(has('X')) p[0]=lk.X; if(has('Y')) p[1]=lk.Y}
  else if(has('dX')||has('dY')){ if(has('dX')) p[0]=a[0]+lk.dX; if(has('dY')) p[1]=a[1]+lk.dY}
  else if(PT&&(has('W')||has('H')||has('D'))) p=PT.t.lock?PT.t.lock(PT,p,lk):p;
  else if(has('L')||has('A')){ let ang=has('A')?lk.A*Math.PI/180:Math.atan2(p[1]-a[1],p[0]-a[0]); const L=has('L')?lk.L:Math.max(0,(p[0]-a[0])*Math.cos(ang)+(p[1]-a[1])*Math.sin(ang)); p=[a[0]+L*Math.cos(ang),a[1]+L*Math.sin(ang)]}
  if(Object.keys(lk).length) kind=kind&&strong(kind)?'':kind;
  AIM={p,kind,snap:kind&&strong(kind)||kind==='near'?{kind,x:p[0],y:p[1]}:null}; return p}
function acquire(p){ if(TRK.some(q=>Math.hypot(q[0]-p[0],q[1]-p[1])<1e-6)) return; clearTimeout(dwellT); dwellT=setTimeout(()=>{ if(!AIM||Math.hypot(AIM.p[0]-p[0],AIM.p[1]-p[1])>1e-6) return; TRK.unshift(p); if(TRK.length>3) TRK.pop()},TOL.dwell)}
curPt=function(){ return mouse?aim(mouse):null};

// ================================================================ number panel: Tab = next field, Enter = take the point
const HUDF={L:'Length',A:'Angle °',dX:'dX',dY:'dY',dZ:'dZ',Z:'Z level',X:'X',Y:'Y',W:'Width',H:'Depth',D:'Radius',F:'Factor'};
function hudFields(){ if(!S||!S.open||drag&&(drag.pan||drag.grip)) return []; if(PT){ if(PT.t.fields){ const f=PT.t.fields(PT); if(f) return f} return PT.pts.length?['L','A','dX','dY']:['X','Y']}
  if(xform&&xform.base) return xform.kind==='rotate'?['A']:xform.kind==='scale'?['F']:xform.kind==='mirror'?['A']:['dX','dY','dZ','L','A'];
  if(mode==='route') return route.length?['L','A','Z','dX','dY']:['X','Y']; if(['walk','measure','pipe','split'].includes(mode)&&draft.length) return ['L','A','dX','dY']; if(['walk','measure','origin'].includes(mode)) return ['X','Y']; return []}
function hudVal(k,p,a){ const d=a?[p[0]-a[0],p[1]-a[1]]:[0,0]; switch(k){ case 'X':return p[0]; case 'Y':return p[1]; case 'dX':return d[0]; case 'dY':return d[1]; case 'dZ':return 0; case 'L':return Math.hypot(d[0],d[1]); case 'F':return 1;
  case 'A': if(xform&&xform.ref){ let g=(Math.atan2(p[1]-xform.base[1],p[0]-xform.base[0])-Math.atan2(xform.ref[1]-xform.base[1],xform.ref[0]-xform.base[0]))*180/Math.PI; return ((g+540)%360)-180} return Math.atan2(d[1],d[0])*180/Math.PI;
  case 'Z':return a&&a.length>2?a[2]:0; default: return PT&&PT.t.val?PT.t.val(PT,k,p):0}}
function hud(){ const h=$('hud'), f=hudFields(), p=mouse&&AIM?AIM.p:null; if(!f.length||!p&&!Object.keys(LOCK).length){ if(h.style.display!=='none'&&!h.contains(document.activeElement)) h.style.display='none'; return}
  const key=f.join(); if(h.dataset.key!==key){ if(h.contains(document.activeElement)) hudBlur(); h.dataset.key=key; h.innerHTML=f.map(k=>`<label>${HUDF[k]}<input type="text" inputmode="decimal" autocomplete="off" data-h="${k}"></label>`).join('')+'<span class="kv">Tab · Enter</span>'}
  h.style.display='flex'; const a=lastPt(); for(const i of h.querySelectorAll('input')){ const k=i.dataset.h; i.classList.toggle('lock',LOCK[k]!==undefined); if(document.activeElement!==i&&p){ i.value=LOCK[k]!==undefined?String(+LOCK[k].toFixed(4)):(+hudVal(k,p,a)).toFixed(k==='A'?1:3)} }
  if(!h.contains(document.activeElement)&&mouse){ const box=$('main').getBoundingClientRect(); let q; if(IN3){ const s=proj3([p[0],p[1],planeZ()]); const r=glc.getBoundingClientRect(); q=s?[r.left-box.left+s[0],r.top-box.top+s[1]]:[20,20]} else { const r=cv.getBoundingClientRect(); q=[r.left-box.left+sx(p[0])/DPR(),r.top-box.top+sy(p[1])/DPR()]}
    h.style.left=Math.max(4,Math.min(q[0]+18,box.width-h.offsetWidth-8))+'px'; h.style.top=Math.max(4,Math.min(q[1]+22,box.height-h.offsetHeight-8))+'px'} }
function hudBlur(){ LOCK={}; const e=document.activeElement; if(e&&$('hud').contains(e)) e.blur()}
function hudFocus(k,ch){ hud(); const h=$('hud'); const i=h.querySelector(k?`[data-h="${k}"]`:'input'); if(!i) return false; i.focus(); if(ch!==undefined&&ch!==null){ i.value=ch; hudRead(i)} else i.select(); return true}
function hudRead(i){ const k=i.dataset.h; let t=i.value.trim(); if(k==='L'&&t.includes('<')){ const [l,g]=t.split('<'); const v=parseLen(l),n=toNum(g); if(!isNaN(v)) LOCK.L=v; if(!isNaN(n)) LOCK.A=n; i.classList.remove('bad'); draw(); ov3Later(); return}
  const v=t===''?undefined:(k==='A'||k==='F')?toNum(t):parseLen(t); i.classList.toggle('bad',v!==undefined&&isNaN(v)); if(v===undefined||isNaN(v)) delete LOCK[k]; else { LOCK[k]=v; if(k==='dX'||k==='dY'){delete LOCK.L;delete LOCK.A} if(k==='L'||k==='A'){delete LOCK.dX;delete LOCK.dY}} if(!mouse) mouse=(lastPt()||[0,0]).slice(0,2).map((v,j)=>v+(j?0:1e-3)); aim(mouse); draw(); ov3Later()}
$('hud').addEventListener('input',e=>{ if(e.target.dataset.h) hudRead(e.target)});
$('hud').addEventListener('keydown',e=>{ const i=e.target; if(!i.dataset.h) return; e.stopPropagation();
  if(e.key==='Tab'){ e.preventDefault(); const l=[...$('hud').querySelectorAll('input')]; const n=l[(l.indexOf(i)+(e.shiftKey?l.length-1:1))%l.length]; if(n===i) return; n.focus(); n.select(); return}
  if(e.key==='Escape'){ e.preventDefault(); hudBlur(); draw(); ov3Later(); return}
  if(e.key==='Enter'){ e.preventDefault(); if($('hud').querySelector('.bad')) return toast('That is not a number. Examples: 2.5 · 2500mm · 8ft · 2,5',true); hudEnter()} });
async function hudEnter(){ const a=lastPt(), lk=Object.assign({},LOCK);
  if(xform&&xform.base){ const x=xform; if(x.kind==='rotate'){ const g=lk.A!==undefined?lk.A:hudVal('A',AIM.p,a); hudBlur(); return doRotate(x.base,g)} if(x.kind==='scale'){ hudBlur(); return doScale(x.base,lk.F||1)} if(x.kind==='mirror'){ const g=(lk.A||0)*Math.PI/180,b=x.base; hudBlur(); return doMirror(b,[b[0]+Math.cos(g),b[1]+Math.sin(g)])}
    const p=AIM.p, any=['dX','dY','L','A'].some(k=>lk[k]!==undefined); const dx=any?p[0]-a[0]:0,dy=any?p[1]-a[1]:0; hudBlur(); return doMove(lk.dX!==undefined||!any?(lk.dX||0):dx,lk.dY!==undefined||!any?(lk.dY||0):(lk.dX!==undefined?0:dy),lk.dZ||0)}
  if(mode==='route'&&lk.Z!==undefined&&route.length){ const l=route[route.length-1]; hudBlur(); route.push([l[0],l[1],r4(lk.Z)]); return draw()}
  const p=aim(mouse).slice(); hudBlur(); await toolClick(p,p,null); if($('hud').style.display!=='none'){ hud() } }

// ================================================================ shape tools
let PT=null;   // {t: tool, pts: [], free: bool}
const OPTS={}; const opt=(m,k)=>{ const o=TOOLS[m].opts.find(x=>x.k===k); const v=(PREF.opt[m]||{})[k]; return v===undefined?o.d:v};
const pz0=()=>+$('newz0').value||0, ph=()=>+$('newh').value||0.1;
const circ=(x,y,r,n)=>{const o=[];n=n||48;for(let t=0;t<n;t++)o.push([x+r*Math.cos(t*2*Math.PI/n),y+r*Math.sin(t*2*Math.PI/n)]);return o};
const mkP=(cls,pts,z0,z1,name)=>Object.assign(blank('prism',cls),{pts:pts.map(p=>[r4(p[0]),r4(p[1])]),z0:r4(z0),z1:r4(z1),name:name||''});
const mkR=(cls,path,od,name)=>Object.assign(blank('run',cls),{path:path.map(p=>p.map(r4)),od:r4(od),z:r4(path[0][2]),name:name||''});
function rectFrom(a,b,c){ // a,b = one side, c = any point on the opposite side
  const ux=b[0]-a[0],uy=b[1]-a[1],L=Math.hypot(ux,uy)||1e-9,nx=-uy/L,ny=ux/L,h=(c[0]-a[0])*nx+(c[1]-a[1])*ny; return [a,b,[b[0]+nx*h,b[1]+ny*h],[a[0]+nx*h,a[1]+ny*h]]}
const box2=(a,b)=>[[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]];
function circ3(a,b,c){ const d=2*(a[0]*(b[1]-c[1])+b[0]*(c[1]-a[1])+c[0]*(a[1]-b[1])); if(Math.abs(d)<1e-9) return null; const A=a[0]*a[0]+a[1]*a[1],B=b[0]*b[0]+b[1]*b[1],C=c[0]*c[0]+c[1]*c[1];
  const x=(A*(b[1]-c[1])+B*(c[1]-a[1])+C*(a[1]-b[1]))/d,y=(A*(c[0]-b[0])+B*(a[0]-c[0])+C*(b[0]-a[0]))/d; return [x,y,Math.hypot(a[0]-x,a[1]-y)]}
function arcPts(a,b,m){ const c=circ3(a,m,b); if(!c) return [a,b]; const [x,y,r]=c; let t0=Math.atan2(a[1]-y,a[0]-x),t1=Math.atan2(b[1]-y,b[0]-x),tm=Math.atan2(m[1]-y,m[0]-x); const nrm=t=>((t-t0)%(2*Math.PI)+2*Math.PI)%(2*Math.PI);
  let sw=nrm(t1); if(nrm(tm)>sw) sw-=2*Math.PI; const n=Math.max(4,Math.min(90,Math.ceil(Math.abs(sw)/Math.acos(Math.max(0.5,1-0.01/Math.max(r,0.02)))/2))); const o=[]; for(let i=0;i<=n;i++) o.push([x+r*Math.cos(t0+sw*i/n),y+r*Math.sin(t0+sw*i/n)]); o[0]=a.slice(0,2); o[n]=b.slice(0,2); return o}
// parallel copy of a path at distance d to its left (mitred corners, limited at very sharp ones)
function offPath(P,d,closed){ const n=P.length,o=[]; const u=(a,b)=>{const l=Math.hypot(b[0]-a[0],b[1]-a[1])||1;return [(b[0]-a[0])/l,(b[1]-a[1])/l]};
  for(let i=0;i<n;i++){ const p=P[i],a=i?P[i-1]:closed?P[n-1]:null,b=i<n-1?P[i+1]:closed?P[0]:null; const d1=a?u(a,p):u(p,b),d2=b?u(p,b):d1; let mx=-d1[1]-d2[1],my=d1[0]+d2[0]; const l=Math.hypot(mx,my); if(l<1e-6){mx=-d1[1];my=d1[0]} else {mx/=l;my/=l}
    const k=Math.min(4,1/Math.max(1e-6,mx*-d1[1]+my*d1[0])); o.push([p[0]+mx*d*k,p[1]+my*d*k])} return o}
function dedup(P,e){ const o=[]; for(const p of P) if(!o.length||Math.hypot(p[0]-o[o.length-1][0],p[1]-o[o.length-1][1])>(e||1e-4)) o.push(p); return o}
function wallItems(P,m){ const t=opt(m,'t'),al=opt(m,'al'),cls=opt(m,'cls'),z0=pz0(),z1=z0+ph(); P=dedup(P); if(P.length<2||!(t>0)) return []; const closed=P.length>3&&Math.hypot(P[0][0]-P[P.length-1][0],P[0][1]-P[P.length-1][1])<1e-6; if(closed) P=P.slice(0,-1);
  const [l,r]=al==='centre'?[t/2,-t/2]:al==='left'?[t,0]:[0,-t]; const A=offPath(P,l,closed),B=offPath(P,r,closed); if(!closed) return [mkP(cls,[...A,...B.reverse()],z0,z1)];
  return P.map((_,i)=>{const j=(i+1)%P.length; return mkP(cls,[A[i],A[j],B[j],B[i]],z0,z1)})}
function shapeItems(pts){ const cls=clsNow(); return [mkP(cls,pts,pz0(),pz0()+ph())]}
function roundItems(x,y,r){ const sh=$('newshape').value, z0=pz0(),h=ph(); let cls=clsNow(); if(!(r>1e-4)) return [];
  if(sh==='sphere') return [Object.assign(blank('sphere',cls),{x:r4(x),y:r4(y),r:r4(r),z:r4(z0+r)})];
  if(sh==='riser'){ let od=2*r,n=''; for(const [k,v] of Object.entries(NPS)) if(Math.abs(v-od)<0.004) n=k; od=NPS[n]||od; return [Object.assign(mkR('pipe',[[x,y,z0],[x,y,z0+h]],od),{nps:n||'OD '+(od*1000).toFixed(0)+' mm'})]}
  if(cls==='equipment') cls='vessel'; return [Object.assign(blank('vcyl',cls),{x:r4(x),y:r4(y),r:r4(r),z0:r4(z0),z1:r4(z0+h)})]}
function stairItems(a,b,m){ const w=opt(m,'w'),rise=Math.max(0.02,opt(m,'rise')),cls=opt(m,'cls'),z0=pz0(),H=ph(),L=Math.hypot(b[0]-a[0],b[1]-a[1]); if(L<0.05||!(w>0)) return []; const n=Math.max(1,Math.min(200,Math.round(H/rise))); const ux=(b[0]-a[0])/L,uy=(b[1]-a[1])/L,nx=-uy*w/2,ny=ux*w/2,o=[];
  for(let i=0;i<n;i++){ const s=L*i/n,e=L*(i+1)/n,q=t=>[a[0]+ux*t,a[1]+uy*t],p=q(s),r=q(e); o.push(mkP(cls,[[p[0]-nx,p[1]-ny],[r[0]-nx,r[1]-ny],[r[0]+nx,r[1]+ny],[p[0]+nx,p[1]+ny]],z0,z0+H*(i+1)/n))} return o}
function rackItems(P,m){ P=dedup(P); if(P.length<2||ph()<=opt(m,'col')) return []; const w=opt(m,'w'),sp=Math.max(0.5,opt(m,'sp')),n=Math.max(0,Math.round(opt(m,'n'))),c=opt(m,'col'),z0=pz0(),zt=z0+ph(),od=NPS[$('newnps').value]||0.1,o=[];
  for(let i=1;i<P.length;i++){ const a=P[i-1],b=P[i],L=Math.hypot(b[0]-a[0],b[1]-a[1]),ux=(b[0]-a[0])/L,uy=(b[1]-a[1])/L,k=Math.max(1,Math.round(L/sp));
    for(let j=i>1?1:0;j<=k;j++){ const x=a[0]+ux*L*j/k,y=a[1]+uy*L*j/k, R=(s,t)=>[x+ux*s-uy*t,y+uy*s+ux*t]; for(const q of [-w/2,w/2]) o.push(mkP('structure',[R(-c/2,q-c/2),R(c/2,q-c/2),R(c/2,q+c/2),R(-c/2,q+c/2)],z0,zt-c)); o.push(mkP('structure',[R(-c/2,-w/2-c/2),R(c/2,-w/2-c/2),R(c/2,w/2+c/2),R(-c/2,w/2+c/2)],zt-c,zt))} }
  for(let q=0;q<n;q++){ const off=n===1?0:-w/2+c+od/2+(w-2*c-od)*q/(n-1); o.push(Object.assign(mkR('pipe',offPath(P,off,false).map(p=>[p[0],p[1],zt+od/2]),od),{nps:$('newnps').value}))} return o}
const O=(k,l,d,t)=>({k,l,d,t:t||'len'}), CLS='cls';
// n = clicks needed (0 = open ended, finish with Enter / right-click / double-click); items() is used for the preview AND the commit
const TOOLS={
 poly:{lbl:'Polygon',min:3,close:true,free:true,opts:[],items:(P)=>shapeItems(P),outline:P=>P,guide:'Click the corners, or hold the button and draw freehand. Click the first corner, <kbd>Enter</kbd> or right-click = close. Type a length / angle at any time (<kbd>Tab</kbd> = next field).'},
 box:{lbl:'Rectangle',n:2,opts:[O('how','From','corner',[['corner','2 corners'],['centre','centre'],['side','side + depth (rotated)']])],
   need:()=>opt('box','how')==='side'?3:2, fields:p=>p.pts.length?(opt('box','how')==='side'&&p.pts.length===1?['L','A']:opt('box','how')==='side'?['H']:['W','H']):null,
   val:(p,k,q)=>{ const a=p.pts[0]; if(opt('box','how')==='side'){ const b=p.pts[1]; const L=Math.hypot(b[0]-a[0],b[1]-a[1])||1; return ((q[0]-a[0])*-(b[1]-a[1])+(q[1]-a[1])*(b[0]-a[0]))/L} const f=opt('box','how')==='centre'?2:1; return Math.abs(k==='W'?q[0]-a[0]:q[1]-a[1])*f},
   lock:(p,q,l)=>{ const a=p.pts[0]; if(opt('box','how')==='side'){ const b=p.pts[1],L=Math.hypot(b[0]-a[0],b[1]-a[1])||1; return [a[0]-(b[1]-a[1])/L*l.H,a[1]+(b[0]-a[0])/L*l.H]} const f=opt('box','how')==='centre'?.5:1,s=(v,d)=>v<0?-d:d; return [l.W!==undefined?a[0]+s(q[0]-a[0],l.W*f):q[0],l.H!==undefined?a[1]+s(q[1]-a[1],l.H*f):q[1]]},
   outline:P=>{ const h=opt('box','how'); if(P.length<2) return []; if(h==='centre'){ const [c,b]=P; return box2([2*c[0]-b[0],2*c[1]-b[1]],b)} if(h==='side') return P.length<3?[]:rectFrom(P[0],P[1],P[2]); return box2(P[0],P[1])},
   items:P=>{ const o=TOOLS.box.outline(P); return o.length&&Math.abs(areaOf(o))>1e-6?shapeItems(o):[]}, guide:'Drag, or click two corners. Type width and depth (<kbd>Tab</kbd>). "From" chooses corners, centre, or a rotated side.'},
 circle:{lbl:'Circle / vessel',opts:[O('how','By','r',[['r','centre + radius'],['d','diameter (2 points)'],['3p','3 points']])], need:()=>opt('circle','how')==='3p'?3:2, fields:p=>p.pts.length&&opt('circle','how')!=='3p'?['D','A']:null,
   val:(p,k,q)=>{ const a=p.pts[0]; return Math.hypot(q[0]-a[0],q[1]-a[1])*(opt('circle','how')==='d'?.5:1)}, lock:(p,q,l)=>{ const a=p.pts[0],g=l.A!==undefined?l.A*Math.PI/180:Math.atan2(q[1]-a[1],q[0]-a[0]),r=l.D!==undefined?l.D*(opt('circle','how')==='d'?2:1):Math.hypot(q[0]-a[0],q[1]-a[1]); return [a[0]+r*Math.cos(g),a[1]+r*Math.sin(g)]},
   c:P=>{ const h=opt('circle','how'); if(P.length<2) return null; if(h==='r') return [P[0][0],P[0][1],Math.hypot(P[1][0]-P[0][0],P[1][1]-P[0][1])]; if(h==='d') return [(P[0][0]+P[1][0])/2,(P[0][1]+P[1][1])/2,Math.hypot(P[1][0]-P[0][0],P[1][1]-P[0][1])/2]; return P.length<3?null:circ3(P[0],P[1],P[2])},
   items:P=>{ const c=TOOLS.circle.c(P); return c?roundItems(...c):[]}, guide:'Click the centre, then the radius (or type it). Shape in the strip: vertical cylinder, sphere or riser.'},
 wall:{lbl:'Wall',min:2,closeTo:true,opts:[O('t','Thickness',0.2),O('al','Line is','centre',[['centre','centre'],['left','right face'],['right','left face']]),O('cls','Class','building','text')],items:P=>wallItems(P,'wall'),guide:'Click the wall line; <kbd>Enter</kbd> or right-click = finish, click the first point = closed room. Thickness and height in the strip above.'},
 arcwall:{lbl:'Curved wall',n:3,opts:[O('t','Thickness',0.2),O('al','Line is','centre',[['centre','centre'],['left','right face'],['right','left face']]),O('cls','Class','building','text')],items:P=>P.length<2?[]:wallItems(P.length<3?P:arcPts(P[0],P[1],P[2]),'arcwall'),guide:'Click the start, the end, then a point on the arc.'},
 drum:{lbl:'Horizontal drum',n:2,opts:[O('d','Diameter',1),O('cls','Class','vessel','text')],items:P=>{ const d=opt('drum','d'); if(P.length<2||!(d>0)||Math.hypot(P[1][0]-P[0][0],P[1][1]-P[0][1])<1e-3) return []; const z=pz0()+d/2; return [mkR(opt('drum','cls'),[[P[0][0],P[0][1],z],[P[1][0],P[1][1],z]],d)]},guide:'Click both ends of the axis. Z0 = bottom of the drum; the diameter is in the strip.'},
 stairs:{lbl:'Stairs / ramp',n:2,opts:[O('w','Width',1),O('rise','Step height',0.2),O('cls','Class','structure','text')],items:P=>P.length<2?[]:stairItems(P[0],P[1],'stairs'),guide:'Click the bottom, then the top of the flight. Height = total rise. For a ramp use a small step height (0.05 m).'},
 rack:{lbl:'Pipe rack',min:2,opts:[O('w','Width',2),O('sp','Column spacing',4),O('col','Column size',0.2),O('n','Pipes',3,'int')],items:P=>rackItems(P,'rack'),guide:'Click the centre line of the rack; <kbd>Enter</kbd> = finish. Height = top of steel; the pipe size comes from "Size".'},
 zone:{lbl:'Zone',n:2,zone:'zone',opts:[O('z0','Floor',0),O('z1','Ceiling',6)],fields:p=>p.pts.length?['W','H']:null,val:(p,k,q)=>Math.abs(k==='W'?q[0]-p.pts[0][0]:q[1]-p.pts[0][1]),lock:(p,q,l)=>TOOLS.nz(p,q,l),items:()=>[],guide:'Click two corners of the detection zone. It goes to the study with "Send to study".'},
 null:{lbl:'Null zone',n:2,zone:'null',opts:[O('z0','From Z',0),O('z1','To Z',3)],fields:p=>p.pts.length?['W','H']:null,val:(p,k,q)=>TOOLS.zone.val(p,k,q),lock:(p,q,l)=>TOOLS.nz(p,q,l),items:()=>[],guide:'Click two corners of the volume that needs no coverage. It belongs to the zone around it.'},
 nz:(p,q,l)=>{ const a=p.pts[0],s=(v,d)=>v<0?-d:d; return [l.W!==undefined?a[0]+s(q[0]-a[0],l.W):q[0],l.H!==undefined?a[1]+s(q[1]-a[1],l.H):q[1]]}};
const isPT=m=>m!=='nz'&&!!TOOLS[m]&&!!TOOLS[m].lbl, needN=t=>t.need?t.need():t.n||0;
function ptPreview(){ if(!PT) return []; const c=mouse&&!drag?aim(mouse):drag&&drag.pt?aim(mouse):null; let P=PT.pts.map(p=>[p[0],p[1]]); if(c&&(!needN(PT.t)||P.length<needN(PT.t))) P=P.concat([c]); return P}
function previewItems(){ if(!PT) return []; try{ const t=PT.t; let P=ptPreview(); if(t.close) P=dedup(P); if(!needN(t)&&P.length<t.min) return []; const l=t.items(P,PT); for(const i of l) i.fp=fpOf(i); return l}catch(e){ return []} }
function toolState(){ if(!S||!S.open) return 'No drawing'; if(drag&&!drag.pan) return 'Editing'; if(PT){ if(!PT.pts.length) return 'Armed'; return (needN(PT.t)?PT.pts.length>=needN(PT.t)-1:PT.pts.length>=PT.t.min)?'Preview':'Active'} if(['select','pan'].includes(mode)) return 'Idle'; if(draft.length||route.length||pipeP1||splitT||xform&&xform.base) return 'Active'; return 'Armed'}
function ptAdd(p){ const t=PT.t, P=PT.pts, l=P[P.length-1]; if(l&&Math.hypot(l[0]-p[0],l[1]-p[1])<Math.max(1e-4,IN3?0:tolW(1.5))) return;
  if((t.close||t.closeTo)&&P.length>=3&&Math.hypot(p[0]-P[0][0],p[1]-P[0][1])<tolW(TOL.close)){ if(t.closeTo) P.push(P[0].slice()); return ptCommit()}
  P.push([r5(p[0]),r5(p[1])]); if(needN(t)&&P.length>=needN(t)) return ptCommit(); draw(); ov3Later(); setGuide()}
const r5=v=>+(+v).toFixed(5);
function ptCommit(){ const t=PT.t, P=PT.pts.map(p=>p.slice()); if(P.length<(needN(t)||t.min)) return toast(`${t.lbl}: ${needN(t)||t.min} points are needed`,true);
  if(t.zone){ const [a,b]=P, x0=Math.min(a[0],b[0]),x1=Math.max(a[0],b[0]),y0=Math.min(a[1],b[1]),y1=Math.max(a[1],b[1]); if((x1-x0)*(y1-y0)<1e-4) return ptReset(); snapshot(); const m=mode; let n=1; const ids=new Set((S.zones||[]).map(z=>z.id)); while(ids.has('Z'+n)) n++; const k=(S.zones||[]).filter(z=>(z.kind||'zone')===t.zone).length+1;
    S.zones=(S.zones||[]).concat([{id:'Z'+n,name:(t.zone==='null'?'Null zone ':'Zone ')+k,kind:t.zone,x0:r4(x0),y0:r4(y0),x1:r4(x1),y1:r4(y1),z0:opt(m,'z0'),z1:opt(m,'z1'),hazards:'all'}]); ptReset(); zoneSel='Z'+n; sel.clear(); changed(); return toast('Zone added - drag its corners to edit, name and heights in the panel')}
  if(t.outline){ let o=t.outline(P); if(t.close) o=cleanOutline(o); const x=o.length>3&&selfCross(o); if(x){ PT.bad=[o[x[0]],o[x[1]]]; draw(); return toast('The outline crosses itself (red marks). Backspace removes the last corner.',true)}
    if(o.length<3||Math.abs(areaOf(o))<1e-6){ ptReset(); return toast('The outline has no area',true)}
    ptReset(); return addSurface(o,{src:t.close?'polygon':'box'})}
  const l=t.items(P,PT); if(!l.length){ ptReset(); return toast('Nothing to add: check the sizes in the strip',true)} ptReset(); addItems(l,t.lbl)}
function ptReset(){ if(PT){PT.pts=[];PT.bad=null;PT.free=false} LOCK={}; GUIDES=[]; TRK=[]; draw(); ov3Later(); setGuide()}
// add several finished items as one undo step (grouped when there is more than one)
function addItems(l,lbl){ snapshot(); let g=''; if(l.length>1){ let n=1; const gs=new Set(S.items.map(i=>i.group)); while(gs.has('G'+String(n).padStart(2,'0'))) n++; g='G'+String(n).padStart(2,'0')}
  for(const it of l){ delete it.fp; it.id=nextId(PRE[it.cls]||(it.kind==='sphere'?'SP':it.kind==='run'?'P':'CU')); it.name=it.name||it.id+(it.nps?' '+it.nps:''); it.group=g; it.src=it.src||mode; if(l.length===1&&!(it.kind==='run'&&it.cls==='pipe')){ autoParent(it); if(it.parent&&it.kind==='run') it.mode='stack'} S.items.push(it)}
  sel=new Set(l.map(i=>i.id)); changed(); tab(l.every(isPipe)?'pipe':'surf'); toast(l.length>1?`${lbl}: ${l.length} parts added as group ${g}`:`${l[0].id} added · ${l[0].cls} · Z ${zr(l[0])[0].toFixed(2)} → ${zr(l[0])[1].toFixed(2)} m`)}

// ================================================================ tool state machine
let LASTTOOL=null, zoneSel=null, leakSel=new Set(), MEAS=[], BUSY=false;
const NEEDSEL=['move','copy','rotate','scale','mirror'];
Object.assign(MODE_T,{scale:'Scale',mirror:'Mirror',offset:'Offset'}); for(const k in TOOLS) if(isPT(k)) MODE_T[k]='Draw · '+TOOLS[k].lbl;
Object.assign(GUIDE,{scale:'Click the base point, then type the factor (e.g. <kbd>1.5</kbd>) and <kbd>Enter</kbd>.',mirror:'Click two points of the mirror line. "Keep original" is in the strip.',measure:'Click two points; the dimension stays on the plan until <kbd>Esc</kbd>.',
 select:'Click = select, <kbd>Tab</kbd> = next item under the cursor. Drag <b>left→right</b> = inside, <b>right→left</b> = touched. Right-click = menu · <kbd>M</kbd> move · <kbd>O</kbd> rotate · <kbd>Ctrl+D</kbd> duplicate · <kbd>Ctrl+K</kbd> all commands.',
 pan:'Drag to pan, wheel to zoom, right-click for the menu. <kbd>V</kbd> select · <kbd>P</kbd> pick · <kbd>L</kbd> pipe · <kbd>R</kbd> rectangle · <kbd>C</kbd> circle · <kbd>Ctrl+K</kbd> all commands.',
 route:'Click the bends of the pipe. Type a length / angle (<kbd>Tab</kbd> = next field); <kbd>Z</kbd> + level + <kbd>Enter</kbd> = vertical leg. <kbd>Enter</kbd>, right-click or double-click = finish, <kbd>Backspace</kbd> = undo a point.',
 walk:'Click the corners along the edge. Lines are followed up to a branch: <kbd>Tab</kbd> next branch, <kbd>Enter</kbd> take it. Close: click the first corner, <kbd>Enter</kbd> or right-click. <kbd>Backspace</kbd> undoes a point.',
 move:'Click the <b>base point</b>, then the <b>target</b>, or type dX, dY, dZ (<kbd>Tab</kbd>) and <kbd>Enter</kbd>.',copy:'Click the <b>base point</b>, then each <b>target</b>; or type dX, dY, dZ. <kbd>Esc</kbd> ends.',rotate:'Click the <b>centre</b>, then type the angle and <kbd>Enter</kbd>, or click a reference point and the target.'});
SNAP_MODES.push('scale','mirror');
{ const old=setGuide; setGuide=function(){ if(PT&&S&&S.open) return guide(PT.t.guide); if(['scale','mirror'].includes(mode)&&S&&S.open) return guide(GUIDE[mode]); if(view==='3d'&&!['select','pan'].includes(mode)&&S&&S.open) return guide(GUIDE[mode]||''); old()} }
{ const base=setMode; setMode=async function(m){ if(NEEDSEL.includes(m)&&!sel.size){ toast('Select items first (V), then '+(MODE_T[m]||m),true); m='select'}
    hudBlur(); $('hud').style.display='none'; TRK=[]; GUIDES=[]; PT=null; if(m!=='measure') MEAS=[]; if(drag) dragCancel(); if(isPT(m)) PT={t:TOOLS[m],pts:[]}; if(!['select','pan'].includes(m)) LASTTOOL=m; if(!['select','pan'].includes(m)&&!NEEDSEL.includes(m)){ zoneSel=null; leakSel.clear()}
    const v=view; const r=base(m); optStrip(); if(PT) graphLater(); if(window.statusBar) statusBar(); ov3Later(); return r} }
// the 3D view stays open while drawing (old setMode went back to split); the snap graph is built in the background
function graphLater(){ if(S&&S.open&&!graph) ensureGraph().catch(()=>{})}
function optStrip(){ const g=$('g_opt'); const t=PT&&PT.t; let h=''; if(t) h=t.opts.map(o=>{ const v=opt(mode,o.k); return Array.isArray(o.t)?`<label>${o.l} <select data-o="${o.k}">${o.t.map(([k,l])=>`<option value="${k}" ${k===v?'selected':''}>${l}</option>`).join('')}</select></label>`:`<label>${o.l} <input type="text" data-o="${o.k}" value="${esc(v)}" ${o.t==='len'?'data-len title="metres, or 200mm, 8in ..."':''} ${o.t==='text'?'list="clslist"':''} style="width:${o.t==='text'?96:62}px"></label>`}).join('');
  if(mode==='mirror') h=`<label><input type="checkbox" id="mirkeep" checked> keep original</label>`; g.innerHTML=h; g.classList.toggle('on',!!h);
  if(t){ const own=t.opts.some(o=>o.k==='cls'); $('g_surf').classList.toggle('on',!t.zone); $('newshape').parentElement.style.display=['poly','box','circle'].includes(mode)?'':'none'; $('newcls').parentElement.style.display=own||mode==='rack'?'none':''; $('newh').parentElement.style.display=mode==='drum'?'none':''; $('g_pipe').classList.toggle('on',mode==='rack')}
  else for(const id of ['newshape','newcls','newh']) $(id).parentElement.style.display=''}
{ const old=ctxStrip; ctxStrip=function(){ old(); if(PT) optStrip()} }
$('g_opt').addEventListener('change',e=>{ const k=e.target.dataset.o; if(!k||!PT) return; const o=PT.t.opts.find(x=>x.k===k); let v=e.target.value; if(o.t==='len') v=parseLen(v); else if(o.t==='int') v=Math.max(0,Math.round(toNum(v)||0)); else if(o.t==='text') v=v.trim()||o.d; (PREF.opt[mode]=PREF.opt[mode]||{})[k]=v; savePref(); e.target.blur(); draw(); ov3Later()});

// every click of every tool, from the plan, the 3D view or the number panel
async function toolClick(w,raw,e){ if(!S||!S.open||BUSY) return; if(PT){ ptAdd(w); LOCK={}; return hud()} BUSY=!['walk','route','leak','valve','move','copy','measure'].includes(mode);   // one server answer at a time
  try{ switch(mode){
   case 'origin': if(S.items.length&&!confirm('Set local (0,0) here? Existing items move with the drawing.')) return; await flushSave(); invalidateGraph(); setState(await api('/api/origin',{x:w[0],y:w[1]})); undoReset(); await loadGeo(true); toast('Origin set - now trace the surfaces'); openStep(4); setMode('pick'); break;
   case 'pick': await pickClick(raw); break; case 'walk': await walkClick(w); break; case 'entity': await entityClick(raw); break; case 'split': await splitClick(raw,w); break; case 'level': await levelClick(raw,e||{clientX:300,clientY:200}); break;
   case 'leak': addLeak(raw); break; case 'valve': addValve(raw); break; case 'pipe2e': await pipe2eClick(raw); break; case 'tpipe': await tracePipeClick(raw); break; case 'cline': await centrelineClick(raw); break; case 'route': routeClick(w); break;
   case 'move': case 'copy': case 'rotate': case 'scale': case 'mirror': xformClick(w); break; case 'parentpick': parentPick(raw); break;
   case 'pipe': case 'measure': if(!draft.length) draft=[w]; else { const a=draft[0]; draft=[]; if(mode==='pipe') addPipe(a,w); else { MEAS.push([a,w]); toast('Distance '+Math.hypot(w[0]-a[0],w[1]-a[1]).toFixed(3)+' m  (dx '+(w[0]-a[0]).toFixed(3)+', dy '+(w[1]-a[1]).toFixed(3)+')')}} } }
  finally{ BUSY=false } LOCK={}; draw(); ov3Later(); if(window.statusBar) statusBar()}
const drafting=()=>!!(PT&&PT.pts.length||draft.length||route.length||pipeP1||splitT||chainsPv||xform&&xform.base);
function finishTool(){ if(PT) return PT.pts.length?ptCommit():false; if(mode==='walk'){ if(chainsPv&&chainsPv.length) acceptChain(); else if(draft.length>=3) finishWalk(); else return false; return true} if(mode==='route'&&route.length>=2){ finishRoute(); return true} return false}
function undoPoint(){ hudBlur(); if(PT&&PT.pts.length){ PT.pts.pop(); PT.bad=null } else if(mode==='route'&&route.length) route.pop(); else if(mode==='walk'&&draft.length){ const n=batches.pop()||1; draft.splice(draft.length-n,n); chainsPv=null } else if(xform&&xform.ref) xform.ref=null; else if(xform&&xform.base) xform.base=null; else if(draft.length) draft.pop(); else if(pipeP1) pipeP1=null; else if(splitT) splitT=null; else return false; setGuide(); draw(); ov3Later(); return true}
function cancelTool(){ hudBlur(); $('hud').style.display='none'; if(drag){ dragCancel(); return} if(drafting()){ if(PT) ptReset(); draft=[];batches=[];chainsPv=null;pipeP1=null;splitT=null;route=[]; if(xform){xform.base=null;xform.ref=null} setGuide(); draw(); ov3Later(); return}
  if(MEAS.length){ MEAS=[]; return draw()} if(mode==='select'||mode==='pan'){ if(sel.size||zoneSel||leakSel.size){ zoneSel=null; leakSel.clear(); clearSel(); ov3Later(); return} return mode==='pan'?0:setMode('pan')} setMode('select')}
function dragCancel(){ const d=drag; drag=null; if(d&&d.snap0&&d.moved){ const s=JSON.parse(d.snap0); S.items=s.items; S.leaks=s.leaks; S.zones=s.zones; for(const it of S.items) it.fp=fpOf(it); renderTable()} cv.style.cursor='crosshair'; draw(); ov3Later()}

// ---------------------------------------------------------------- modify: mirror, scale, array, offset, merge
xformClick=function(w){ if(!sel.size) return toast('Select items first',true); if(!xform) xform={kind:mode}; if(!xform.base){ xform.base=w; setGuide(); return draw()}
  if(mode==='mirror') return doMirror(xform.base,w); if(mode==='scale') return hudFocus('F'); if(mode==='rotate'){ if(!xform.ref){ xform.ref=w; setGuide(); return draw()} return doRotate(xform.base,hudVal('A',w,xform.base))}
  doMove(w[0]-xform.base[0],w[1]-xform.base[1],0)};
function mirIt(it,a,b){ const dx=b[0]-a[0],dy=b[1]-a[1],L2=dx*dx+dy*dy, M=p=>{ const t=((p[0]-a[0])*dx+(p[1]-a[1])*dy)/L2; return [r4(2*(a[0]+t*dx)-p[0]),r4(2*(a[1]+t*dy)-p[1])]};
  [it.x1,it.y1]=M([it.x1,it.y1]);[it.x2,it.y2]=M([it.x2,it.y2]);[it.x,it.y]=M([it.x,it.y]); it.pts=it.pts.map(M).reverse(); it.path=(it.path||[]).map(p=>[...M(p),p[2]]); it.closures=(it.closures||[]).map(q=>[...M([q[0],q[1]]),...M([q[2],q[3]])]); it.outline=(it.outline||[]).map(M); if(it.kind==='valve'&&Math.abs(Math.abs(Math.atan2(dy,dx)*180/Math.PI)%90-45)<22.5){const t=it.lx;it.lx=it.ly;it.ly=t}}
function doMirror(a,b){ if(Math.hypot(b[0]-a[0],b[1]-a[1])<1e-6) return toast('Pick two different points',true); snapshot(); const keep=$('mirkeep')?$('mirkeep').checked:true; const its=keep?cloneSel():selItems(); for(const it of its) mirIt(it,a,b); const ids=new Set(its.map(i=>i.id)); detach(ids); xform.base=null; sel=ids; changed(); toast(its.length+' item(s) mirrored'); setGuide()}
function doScale(c,f){ if(!(f>0)) return toast('The factor must be above 0',true); snapshot(); const M=p=>[r4(c[0]+(p[0]-c[0])*f),r4(c[1]+(p[1]-c[1])*f)]; for(const it of selItems()){ const zb=zr(it)[0]; [it.x1,it.y1]=M([it.x1,it.y1]);[it.x2,it.y2]=M([it.x2,it.y2]);[it.x,it.y]=M([it.x,it.y]); it.pts=it.pts.map(M); it.outline=(it.outline||[]).map(M); it.closures=[]; it.path=(it.path||[]).map(p=>[...M(p),p[2]]); it.r=r4(it.r*f); if(it.kind==='sphere') it.z=r4(zb+it.r); if(it.kind==='valve'){it.lx=r4(it.lx*f);it.ly=r4(it.ly*f)} if(it.kind==='run'&&it.cls!=='pipe'){ it.od=r4(it.od*f); moveIt(it,0,0,zb-zr(it)[0])} } detach(new Set(sel)); xform.base=null; changed(); toast('Scaled in plan by '+f+' (heights and pipe sizes are kept)'); setGuide()}
function askForm(title,fields,ok,cb){ const m=$('dlg'); m.innerHTML=`<div class="dlgb"><b>${title}</b><div class="pg two">${fields.map(f=>`<div><label>${f.l}</label><input type="text" id="dl_${f.k}" value="${esc(f.d)}"></div>`).join('')}</div><div class="row" style="margin-top:10px"><span></span><button onclick="dlgClose()">Cancel</button><button class="p" id="dl_ok">${ok}</button></div></div>`; m.style.display='flex'; const go=()=>{ const v={}; for(const f of fields){ v[f.k]=f.t==='int'?Math.round(toNum($('dl_'+f.k).value)):f.t==='text'?$('dl_'+f.k).value.trim():parseLen($('dl_'+f.k).value); if(f.t!=='text'&&isNaN(v[f.k])) return toast(f.l+': not a number',true)} dlgClose(); cb(v)}; $('dl_ok').onclick=go; m.onkeydown=e=>{ e.stopPropagation(); if(e.key==='Enter'){e.preventDefault();go()} if(e.key==='Escape') dlgClose()}; const i=m.querySelector('input'); i.focus(); i.select()}
function dlgClose(){ const m=$('dlg'); m.onkeydown=null; if(document.activeElement) document.activeElement.blur(); m.style.display='none'; m.innerHTML=''}
function arraySel(){ if(!sel.size) return toast('Select items first',true); const b=selBox(); askForm('Array (copies in rows and columns)',[{k:'nx',l:'Columns (X)',d:3,t:'int'},{k:'ny',l:'Rows (Y)',d:1,t:'int'},{k:'dx',l:'Spacing X (m)',d:r4(b[2]-b[0]+1)},{k:'dy',l:'Spacing Y (m)',d:r4(b[3]-b[1]+1)}],'Create',v=>{ if(!(v.nx>0&&v.ny>0)||v.nx*v.ny*sel.size>3000) return toast('Choose at least 1 x 1 and at most 3000 copies',true); snapshot(); const all=new Set(sel), src=new Set(sel); for(let i=0;i<v.nx;i++) for(let j=0;j<v.ny;j++){ if(!i&&!j) continue; sel=new Set(src); for(const c of cloneSel()){ moveIt(c,i*v.dx,j*v.dy,0); all.add(c.id)} } sel=all; changed(); toast((v.nx*v.ny-1)*src.size+' copies added')})}
function offsetSel(){ const its=selItems().filter(i=>i.kind==='prism'||i.kind==='vcyl'||i.kind==='run'); if(!its.length) return toast('Select surfaces, cylinders or pipes first',true); askForm('Offset (a parallel copy)',[{k:'d',l:'Distance (m), minus = inside / right',d:0.5}],'Create',v=>{ if(!v.d) return; snapshot(); const keep=new Set(sel), out=[]; sel=new Set(its.map(i=>i.id)); for(const c of cloneSel()){ if(c.kind==='vcyl') c.r=r4(c.r+v.d); else if(c.kind==='run') c.path=offPath(c.path,v.d,false).map((p,k)=>[r4(p[0]),r4(p[1]),c.path[k][2]]); else { const ccw=areaOf(c.pts)>0; const q=offPath(c.pts,ccw?-v.d:v.d,true); if(selfCross(q)||areaOf(q)*areaOf(c.pts)<=0){ S.items.splice(S.items.indexOf(c),1); continue} c.pts=q.map(p=>[r4(p[0]),r4(p[1])]); c.outline=[]} if(c.kind==='vcyl'&&!(c.r>0.001)){ S.items.splice(S.items.indexOf(c),1); continue} out.push(c.id)} if(!out.length){ UNDO.pop(); sel=keep; return toast('That distance is larger than the shape',true)} sel=new Set(out); changed(); toast(out.length+' offset copy(ies) added')})}
async function mergeSel(){ const ids=selItems().filter(i=>i.kind==='prism').map(i=>i.id); if(ids.length<2) return toast('Select two or more touching surfaces',true); snapshot(); try{ await flushSave(); setState(await api('/api/items/merge',{ids})); sel=new Set([ids.find(i=>S.items.some(x=>x.id===i))]); STRIP_KEY=''; renderTable(); toast('Merged into one surface')}catch(e){ UNDO.pop()} }
async function repair(ids){ snapshot(); try{ await flushSave(); const j=await api('/api/items/repair',{ids}); setState(j); sel=new Set([...sel].filter(i=>S.items.some(x=>x.id===i))); renderTable(); toast(j.repaired.length?j.repaired.join('\n'):'Nothing to repair')}catch(e){ UNDO.pop()} }
function selBox(){ let b=[1e18,1e18,-1e18,-1e18]; for(const it of selItems()) for(const p of it.fp) b=[Math.min(b[0],p[0]),Math.min(b[1],p[1]),Math.max(b[2],p[0]),Math.max(b[3],p[1])]; return b}
bulkParent=function(){ if(!selItems().some(isSurf)) return toast('Select surfaces first',true); setMode('parentpick'); guide('Click the surface the selected one(s) sit on (<kbd>Esc</kbd> = cancel).')};
function parentPick(raw){ const p=itemAt(raw,i=>i.kind==='prism'&&!i.candidate); setMode('select'); if(!p) return toast('No surface there',true); snapshot(); for(const i of selItems().filter(isSurf)){ if(descendants(i.id).has(p.id)||i===p) continue; i.parent=p.id; i.mode=(i.cls==='pit'&&i.kind==='prism')?'hole':'stack'} changed(); toast('Now on top of '+p.id)}
delSel=function(){ if(leakSel.size||zoneSel){ snapshot(); if(leakSel.size) S.leaks=S.leaks.filter((_,i)=>!leakSel.has(i)); if(zoneSel) S.zones=S.zones.filter(z=>z.id!==zoneSel); leakSel.clear(); zoneSel=null; changed(); return toast('Deleted - Ctrl+Z to undo')} const its=selItems().filter(i=>!i.lock); if(!its.length) return sel.size?toast('The selection is locked',true):0; snapshot(); const del=new Set(its.map(i=>i.id)); for(const i of S.items) if(del.has(i.parent)){i.parent='';i.mode='solid'} S.items=S.items.filter(i=>!del.has(i.id)); sel.clear(); changed(); toast(del.size+' item(s) deleted - Ctrl+Z to undo')};

// ================================================================ what is under the pointer
function leakAt(w){ if(!pf('leak')) return -1; const R=tolW(TOL.grab); let b=-1,bd=R; (S.leaks||[]).forEach((l,i)=>{ const d=Math.hypot(l.x-w[0],l.y-w[1]); if(d<bd){bd=d;b=i}}); return b}
function zoneGrip(w){ const z=(S.zones||[]).find(z=>z.id===zoneSel); if(!z) return null; const R=tolW(TOL.grab); for(const [a,b] of [['x0','y0'],['x1','y0'],['x1','y1'],['x0','y1']]) if(Math.hypot(z[a]-w[0],z[b]-w[1])<R) return {z,a,b}; return null}
function zoneAt(w){ if(!pf('zone')) return null; const R=tolW(TOL.grab*.7); return (S.zones||[]).filter(z=>w[0]>z.x0-R&&w[0]<z.x1+R&&w[1]>z.y0-R&&w[1]<z.y1+R&&(Math.min(Math.abs(w[0]-z.x0),Math.abs(w[0]-z.x1))<R||Math.min(Math.abs(w[1]-z.y0),Math.abs(w[1]-z.y1))<R)).sort((a,b)=>(a.x1-a.x0)*(a.y1-a.y0)-(b.x1-b.x0)*(b.y1-b.y0))[0]||null}
const pf=k=>{ const v=$('pickf').value; return v==='all'||v===k};
function stackAt(w){ const ex=$('showex').checked; return S.items.filter(it=>!(it.lock||mode==='select'&&!pf(isPipe(it)?'pipe':'surf')||HIDE.has(it.cls)||!it.include&&!ex&&!it.candidate)&&it.fp&&hitFp(it,w)).sort((a,b)=>Math.abs(areaOf(a.fp))-Math.abs(areaOf(b.fp)))}
// thin pipes stay easy to hit when zoomed out
function hitFp(it,w){ if(pipLocal(w[0],w[1],it.fp)) return true; const R=tolW(4); if(it.kind==='run'){ for(let i=1;i<it.path.length;i++) if(segD(w[0],w[1],it.path[i-1],it.path[i])[0]<R) return true; return false} if(it.kind==='pipe') return segD(w[0],w[1],[it.x1,it.y1],[it.x2,it.y2])[0]<R; return false}
itemAt=function(w,filter){ return stackAt(w).find(i=>!filter||filter(i))||null};
let CADBB=null;
function cadAt(w){ if(!G) return null; if(!CADBB||CADBB.g!==G){ const n=G.polys.length,b=new Float32Array(n*4); G.polys.forEach(([l,f],i)=>{ let a=1e9,c=1e9,d=-1e9,e=-1e9; for(let k=0;k<f.length;k+=2){a=Math.min(a,f[k]);d=Math.max(d,f[k]);c=Math.min(c,f[k+1]);e=Math.max(e,f[k+1])} b.set([a,c,d,e],i*4)}); CADBB={g:G,b}}
  const R=tolW(7),B=CADBB.b; let best=null,bd=R; for(let i=0;i<G.polys.length;i++){ if(w[0]<B[i*4]-R||w[0]>B[i*4+2]+R||w[1]<B[i*4+1]-R||w[1]>B[i*4+3]+R) continue; const [li,f]=G.polys[i]; if(!layerOn(G.layers[li])) continue; for(let k=2;k<f.length;k+=2){ const d=segD(w[0],w[1],[f[k-2],f[k-1]],[f[k],f[k+1]])[0]; if(d<bd){bd=d;best=i}}} return best===null?null:{i:best,layer:G.layers[G.polys[best][0]]}}
let CYC=null;
function cycleSel(){ if(!mouse||!S) return; const l=stackAt(mouse); if(!l.length) return toast('Nothing under the cursor'); const key=l.map(i=>i.id).join(); if(!CYC||CYC.key!==key) CYC={key,i:sel.size===1?l.findIndex(i=>sel.has(i.id)):-1}; CYC.i=(CYC.i+1)%l.length; const it=l[CYC.i]; sel=new Set([it.id]); zoneSel=null; leakSel.clear(); showRow(it); draw(); ov3Later(); $('status').textContent=`${CYC.i+1} / ${l.length}: ${it.name} · ${it.cls}`; toast(`${CYC.i+1} of ${l.length} under the cursor: ${it.name}`)}
function selLike(){ const a=selItems(); if(!a.length) return toast('Select one item first',true); const k=i=>i.kind+'|'+i.cls+'|'+(i.nps||''); const ks=new Set(a.map(k)); S.items.forEach(i=>{ if(!i.candidate&&!i.lock&&ks.has(k(i))) sel.add(i.id)}); renderTable(); draw(); toast(sel.size+' similar items selected')}
function selLayer(){ const ls=new Set(selItems().map(i=>i.layer)); if(!ls.size) return toast('Select one item first',true); S.items.forEach(i=>{ if(!i.candidate&&!i.lock&&ls.has(i.layer)) sel.add(i.id)}); renderTable(); draw(); toast(sel.size+' items from the same drawing layer')}

// ================================================================ pointer (plan view)
let downAt=null;
const ptXY=e=>{const r=cv.getBoundingClientRect(); return [wx((e.clientX-r.left)*cv.width/r.width),wy((e.clientY-r.top)*cv.height/r.height)]};
evW=ptXY;
cv.addEventListener('pointerdown',e=>{ if(e.pointerType==='mouse'||e.pointerType==='pen') try{cv.setPointerCapture(e.pointerId)}catch(x){} if(document.activeElement&&document.activeElement!==document.body) document.activeElement.blur(); IN3=false; justDragged=false; hidePopup(); if(!S||!S.open) return; const w=ptXY(e); mouse=w; SHIFT=e.shiftKey; downAt=[e.clientX,e.clientY,w]; const add=e.shiftKey||e.ctrlKey||e.metaKey, b={x:e.clientX,y:e.clientY,w,shift:add,alt:e.altKey,button:e.button};
  if(e.button===1||e.button===2||mode==='pan'&&e.button===0&&!gripAt(w)&&!zoneGrip(w)){ drag={...b,pan:true,cx:V.cx,cy:V.cy}; cv.style.cursor='grabbing'; return}
  if(e.button!==0) return;
  if(['select','pan'].includes(mode)){ const g=gripAt(w); if(g){ drag={...b,grip:g,snap0:plain()}; requestSnap(w); return} const zg=zoneGrip(w); if(zg){ drag={...b,zone:zg,snap0:plain()}; return}
    const li=leakAt(w); if(li>=0){ if(!add) sel.clear(),leakSel.clear(); zoneSel=null; add&&leakSel.has(li)?leakSel.delete(li):leakSel.add(li); renderTable(); drag={...b,leak:li,snap0:plain(),last:w}; draw(); return}
    if(mode==='select'){ const hit=itemAt(w); if(!add&&!e.altKey&&hit&&sel.has(hit.id)){ drag={...b,body:true,last:w,snap0:plain()}; return} drag={...b,rect:true}} return}
  if(mode==='window'){ drag={...b,rect:true,w:aim(w).slice()}; return}
  if(PT&&(PT.t.free||needN(PT.t)===2)) drag={...b,pt:true,a:aim(w).slice(),n:PT.pts.length}});
cv.addEventListener('pointermove',e=>{ IN3=false; SHIFT=e.shiftKey; if(!S||!S.open) return; const w=ptXY(e); mouse=w; const d=drag, far=d&&Math.abs(e.clientX-d.x)+Math.abs(e.clientY-d.y)>TOL.click;
  if(d&&d.pan){ if(far) d.moved=true; if(d.moved){ V.cx=d.cx-(e.clientX-d.x)*DPR()/V.k; V.cy=d.cy+(e.clientY-d.y)*DPR()/V.k; draw()} return}
  if(d&&!d.rect&&!d.pt){ if(far) d.moved=true; if(!d.moved) return; if(d.grip){ requestSnap(w); applyGrip(d.grip,aim(w),e.shiftKey,e.altKey)}
    else if(d.zone){ const p=aim(w),{z,a,b}=d.zone; z[a]=r4(p[0]); z[b]=r4(p[1]); $('status').textContent=`zone ${Math.abs(z.x1-z.x0).toFixed(2)} × ${Math.abs(z.y1-z.y0).toFixed(2)} m`}
    else { let c=w; if(e.shiftKey){ const dx=w[0]-d.w[0],dy=w[1]-d.w[1]; c=Math.abs(dx)>=Math.abs(dy)?[w[0],d.w[1]]:[d.w[0],w[1]]} const dx=c[0]-d.last[0],dy=c[1]-d.last[1]; if(d.body) for(const it of selItems()){ if(it.lock) continue; moveIt(it,dx,dy,0); it.fp=fpOf(it)} else for(const i of leakSel){ const l=S.leaks[i]; if(l){ l.x+=dx; l.y+=dy}} d.last=c; $('status').textContent=`move dx ${(c[0]-d.w[0]).toFixed(3)}  dy ${(c[1]-d.w[1]).toFixed(3)} m  (Shift = straight)`} draw(); ov3Later(); return}
  if(d&&d.pt){ if(far) d.moved=true; if(d.moved&&PT&&PT.t.free&&!PT.pts.length) { PT.free=true; PT.pts=[d.a]} if(d.moved&&PT&&PT.free){ const l=PT.pts[PT.pts.length-1]; if(Math.hypot(w[0]-l[0],w[1]-l[1])>tolW(3)) PT.pts.push([w[0],w[1]])} else if(d.moved&&PT&&!PT.t.free&&!PT.pts.length) PT.pts=[d.a]}
  if(snapOn()) requestSnap(w); else snapRes=null; if(mode==='pick') requestPick(w); const c=aim(w)||w;
  if(['select','pan'].includes(mode)&&!d){ const g=gripAt(w)||zoneGrip(w); cv.style.cursor=g?'move':mode==='pan'?'grab':'crosshair'; $('status').textContent=g&&g.tip||''} else if(mode!=='pick') $('status').textContent=AIM&&AIM.kind?'snap: '+AIM.kind:'';
  hud(); draw(); ov3Later(); if(window.statusBar) statusBar(true)});
async function ptUp(e){ const d=drag; if(!d) return; drag=null; cv.style.cursor=mode==='pan'?'grab':'crosshair';
  if(d.pan){ if(!d.moved&&d.button===2) return rightClick(d.w,e); if(!d.moved&&d.button===0) pickSel(d); return}
  if(d.grip||d.body||d.zone||d.leak!==undefined){ if(d.moved){ UNDO.push(d.snap0); if(UNDO.length>100) UNDO.shift(); REDO=[]; if(d.body) detach(new Set(sel)); if(d.grip&&d.grip.it.kind==='prism') d.grip.it.outline=[]; if(d.zone){ const z=d.zone.z; for(const [a,b] of [['x0','x1'],['y0','y1']]) if(z[a]>z[b]){const t=z[a];z[a]=z[b];z[b]=t}} for(const i of leakSel){const l=S.leaks[i]; if(l){l.x=r4(l.x);l.y=r4(l.y)}} changed(); toast(d.body||d.leak!==undefined?'Moved - Ctrl+Z to undo':'Edited - Ctrl+Z to undo')} else if(d.body) pickSel(d); return}
  if(d.rect){ const a=d.w,b=mode==='window'?aim(ptXY(e)):ptXY(e), small=Math.abs(a[0]-b[0])<tolW(TOL.click)&&Math.abs(a[1]-b[1])<tolW(TOL.click);
    if(mode==='window'){ if(small) return; await flushSave(); invalidateGraph(); setState(await api('/api/window',{x0:a[0],y0:a[1],x1:b[0],y1:b[1]})); await loadGeo(false); fit(); toast('Window set - now pick the origin'); return setMode('origin')}
    if(small) return pickSel(d); if(!d.shift){ sel.clear(); leakSel.clear()} zoneSel=null; rectSel(a,b,d.alt); for(const i of [...sel]){ const it=S.items.find(x=>x.id===i); if(it&&(it.lock||!pf(isPipe(it)?'pipe':'surf'))) sel.delete(i)} if(pf('leak')&&$('pickf').value==='leak') S.leaks.forEach((l,i)=>{ if(l.x>=Math.min(a[0],b[0])&&l.x<=Math.max(a[0],b[0])&&l.y>=Math.min(a[1],b[1])&&l.y<=Math.max(a[1],b[1])) leakSel.add(i)}); renderTable(); draw(); return}
  if(d.pt){ if(!d.moved) return; justDragged=true; if(PT&&PT.free){ PT.free=false; const P=rdp(PT.pts,tolW(1.6)); if(P.length>=3){ PT.pts=P; return ptCommit()} return ptReset()} if(PT&&PT.pts.length===1) ptAdd(aim(ptXY(e)))} }
cv.addEventListener('pointerup',ptUp);
cv.addEventListener('pointercancel',()=>dragCancel());
window.addEventListener('blur',()=>{ if(drag) dragCancel(); SHIFT=false});
function pickSel(d){ if(!d.shift){ sel.clear(); leakSel.clear()} const li=leakAt(d.w), hit=li<0&&itemAt(d.w); zoneSel=null; if(li>=0) leakSel.add(li); else if(hit) pickAt(d.w,true,d.alt); else { const z=zoneAt(d.w); if(z) zoneSel=z.id} CYC=null; renderTable(); draw(); ov3Later()}
cv.addEventListener('click',e=>{ if(e.button!==0||!S||!S.open) return; if(justDragged){justDragged=false;return} if(downAt&&Math.abs(e.clientX-downAt[0])+Math.abs(e.clientY-downAt[1])>TOL.click*2) return; if(['select','pan','window'].includes(mode)) return; const raw=downAt?downAt[2]:ptXY(e); mouse=raw;   // the previewed point (click events are rounded to whole pixels)
  toolClick(aim(raw).slice(),raw,e)});
cv.addEventListener('dblclick',e=>{ if(PT&&!needN(PT.t)&&PT.pts.length>=PT.t.min) return ptCommit(); if(mode==='walk'&&draft.length>=3) return finishWalk(); if(mode==='route'&&route.length>=2) return finishRoute(); if(['select','pan'].includes(mode)){ const g=gripAt(ptXY(e)); if(g&&(g.t==='v'||g.t==='pv')) delVertex(g) } });
// mouse wheel = zoom at the cursor; trackpad: two fingers = pan, pinch = zoom
cv.addEventListener('wheel',e=>{ e.preventDefault(); if(!e.ctrlKey&&e.deltaMode===0&&e.deltaX!==0&&Math.abs(e.deltaY)<60&&!e.shiftKey){ V.cx+=e.deltaX*DPR()/V.k; V.cy-=e.deltaY*DPR()/V.k; draw(); return} const w=ptXY(e),f=Math.pow(e.ctrlKey?1.01:1.0016,-e.deltaY*(e.deltaMode===1?33:1)); V.k=Math.max(1e-4,Math.min(V.k*f,2e4*DPR()));   // closest: 1 pixel = 0.05 mm
  const w2=ptXY(e); V.cx+=w[0]-w2[0]; V.cy+=w[1]-w2[1]; draw(); if(window.statusBar) statusBar(true)},{passive:false});
function rdp(P,eps){ if(P.length<3) return P; const keep=new Uint8Array(P.length); keep[0]=keep[P.length-1]=1; const st=[[0,P.length-1]]; while(st.length){ const [a,b]=st.pop(); let m=0,mi=-1; for(let i=a+1;i<b;i++){ const d=segD(P[i][0],P[i][1],P[a],P[b])[0]; if(d>m){m=d;mi=i}} if(m>eps){ keep[mi]=1; st.push([a,mi],[mi,b])} } return P.filter((_,i)=>keep[i])}
function rightClick(w,e){ if(drafting()) return draftMenu(w,e); if(!['select','pan'].includes(mode)) return setMode('select'); itemMenu(w,e)}

// a grip on an edge of a rectangle pushes the whole edge; on other outlines it adds a corner (Alt swaps the two)
const isRect4=P=>P.length===4&&[0,1,2,3].every(i=>{const a=P[i],b=P[(i+1)%4],c=P[(i+2)%4],u=[b[0]-a[0],b[1]-a[1]],v=[c[0]-b[0],c[1]-b[1]];return Math.abs(u[0]*v[0]+u[1]*v[1])<1e-3*Math.hypot(...u)*Math.hypot(...v)});
{ const og=gripsOf, oa=applyGrip; gripsOf=function(it){ if(it.lock) return []; const g=og(it); if(it.kind==='prism'){ const r=isRect4(it.pts); for(const q of g) if(q.t==='mid'){ q.rect=r; q.tip=r?'drag to push / pull this side · Alt = add a corner':'drag to add a corner · Alt = push / pull this side'} } return g};
  applyGrip=function(g,c,straight,alt){ const it=g.it; if(g.t==='mid'&&(!!g.rect!==!!alt)){ g.t='edge'; const P=it.pts,n=P.length; g.a=P[g.i].slice(); g.b=P[(g.i+1)%n].slice()}
    if(g.t==='edge'){ const n=it.pts.length,L=Math.hypot(g.b[0]-g.a[0],g.b[1]-g.a[1])||1,nx=-(g.b[1]-g.a[1])/L,ny=(g.b[0]-g.a[0])/L,d=(c[0]-g.a[0])*nx+(c[1]-g.a[1])*ny; it.pts[g.i]=[r4(g.a[0]+nx*d),r4(g.a[1]+ny*d)]; it.pts[(g.i+1)%n]=[r4(g.b[0]+nx*d),r4(g.b[1]+ny*d)]; it.fp=fpOf(it); $('status').textContent='side moved '+d.toFixed(3)+' m'; return}
    oa(g,c,straight)} }

// ================================================================ keyboard (physical keys: works with the Arabic layout too)
const keyOf=e=>/^Key[A-Z]$/.test(e.code||'')?e.code[3].toLowerCase():e.key.length===1?normNum(e.key).toLowerCase()||e.key:e.key;
const typing=t=>t&&(t.tagName==='TEXTAREA'||t.tagName==='SELECT'||t.isContentEditable||t.tagName==='INPUT'&&!['checkbox','radio','range','button','color','file'].includes(t.type));
const KEYMAP={v:'select',p:'pick',l:'route',r:'box',c:'circle',w:'walk',e:'entity',s:'split',t:'tpipe',k:'cline',m:'move',o:'rotate',d:'measure',g:'poly',b:'wall',h:'drum',n:'level',z:'zone',i:'leak'};
document.addEventListener('keydown',e=>{ SHIFT=e.shiftKey; const k=keyOf(e), mod=e.ctrlKey||e.metaKey, t=e.target; if($('dlg').style.display==='flex'||$('pal').style.display==='flex') return;
  if(typing(t)){ if(e.key==='Escape'||e.key==='Enter'&&t.tagName==='INPUT') t.blur(); if(!(mod&&(k==='k'||k==='s'))) return}
  if(mod){ const f={z:()=>e.shiftKey?redo():drafting()?undoPoint():undo(),y:redo,a:selectAll,g:()=>e.shiftKey?ungroupSel():groupSel(),d:dupSel,k:()=>palette(),c:()=>{CLIP=selItems().map(i=>i.id); CLIP.length&&toast(CLIP.length+' item(s) copied - Ctrl+V to place')},v:pasteClip,s:async()=>{ await flushSave(); toast('Saved')}}[k]; if(f){ if(k==='c'&&String(getSelection())) return; e.preventDefault(); f()} return}
  if(e.altKey) return; if(!S||!S.open) return; const has=drafting();
  switch(e.key){ case 'Escape': return cancelTool(); case 'Backspace': e.preventDefault(); return void(undoPoint()||sel.size&&delSel()); case 'Delete': return delSel();
   case 'Enter': case ' ': e.preventDefault(); if(e.repeat) return; if(has) return void finishTool(); if(['select','pan'].includes(mode)&&LASTTOOL) return setMode(LASTTOOL); return;
   case 'Tab': e.preventDefault(); if(chainsPv&&chainsPv.length){ chainIdx=(chainIdx+(e.shiftKey?chainsPv.length-1:1))%chainsPv.length; return draw()} if(!['select','pan'].includes(mode)&&hudFields().length) return hudFocus(); return cycleSel();
   case 'F8': e.preventDefault(); return togglePref('ortho'); case 'F9': e.preventDefault(); return togglePref('grid'); case 'F10': e.preventDefault(); return cyclePolar(); case 'F3': e.preventDefault(); $('snap').checked=!$('snap').checked; savePref(); return toast('Snap '+($('snap').checked?'on':'off')); case '?': return shortcutsHelp();
   case 'ArrowLeft': case 'ArrowRight': case 'ArrowUp': case 'ArrowDown': if(!sel.size||!['select','pan'].includes(mode)) return; e.preventDefault(); { const s=(PREF.grid?PREF.gridStep:0.1)*(e.shiftKey?10:1),d={ArrowLeft:[-s,0],ArrowRight:[s,0],ArrowUp:[0,s],ArrowDown:[0,-s]}[e.key]; if(!e.repeat) snapshot(); for(const it of selItems()) if(!it.lock) moveIt(it,d[0],d[1],0); detach(new Set(sel)); return changed()} }
  if(/^[0-9.,\-+]$/.test(k)&&hudFields().length){ e.preventDefault(); return hudFocus(null,k===','?'.':k)}
  if(mode==='route'&&k==='z'&&route.length){ e.preventDefault(); return hudFocus('Z','')}
  if(k==='f'){ if(e.shiftKey&&sel.size) return zoomSel(); if(view==='3d') loadMesh(true); else { fit(); if(view==='split') loadMesh(true)} return}
  if(e.shiftKey&&k==='c') return setMode('copy');
  if(KEYMAP[k]&&!e.repeat) railTool(KEYMAP[k]) });
document.addEventListener('keyup',e=>{ if(e.key==='Shift'){ SHIFT=false; if(mouse) draw()} });
document.addEventListener('click',e=>{ const b=e.target.closest&&e.target.closest('button,input[type=checkbox]'); if(b) b.blur()});
let CLIP=[]; function pasteClip(){ const its=S.items.filter(i=>CLIP.includes(i.id)); if(!its.length) return toast('Copy items first (Ctrl+C)'); sel=new Set(its.map(i=>i.id)); setMode('copy'); const b=selBox(); xform={kind:'copy',base:[(b[0]+b[2])/2,(b[1]+b[3])/2]}; renderTable(); guide('Click where the copy goes (<kbd>Esc</kbd> = end).')}
function togglePref(k){ PREF[k]=!PREF[k]; if(k==='ortho') $('ortho').checked=PREF[k]; savePref(); toast(({ortho:'Ortho',grid:'Grid snap',track:'Tracking'})[k]+(PREF[k]?' on':' off')); draw()}
function cyclePolar(){ const l=[0,15,30,45,90]; PREF.polar=l[(l.indexOf(PREF.polar)+1)%l.length]; savePref(); toast(PREF.polar?'Polar guides every '+PREF.polar+'°':'Polar guides off'); draw()}
$('ortho').addEventListener('change',()=>{PREF.ortho=$('ortho').checked; savePref()});

// ================================================================ drawing on the plan: previews, guides, glyphs
const TC='#e8590c';
function paintDraft(){ const d=DPR(); if(!S||!S.open) return; const cur=mouse&&!IN3?aim(mouse):IN3&&AIM?AIM.p:null;
  for(const z of S.zones||[]){ const on=z.id===zoneSel, col=z.kind==='null'?'#868e96':'#1c64f2'; poly(box2([z.x0,z.y0],[z.x1,z.y1]),true); ctx.fillStyle=col+'14'; ctx.fill(); ctx.strokeStyle=col; ctx.lineWidth=(on?2.6:1.5)*d; ctx.setLineDash([9*d,5*d]); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle=col; ctx.font=`600 ${11*d}px Segoe UI`; ctx.fillText(`${z.name}  Z ${(+z.z0).toFixed(1)}–${(+z.z1).toFixed(1)}`,sx(z.x0)+5*d,sy(z.y1)+14*d); if(on) for(const p of box2([z.x0,z.y0],[z.x1,z.y1])){ ctx.fillRect(sx(p[0])-4*d,sy(p[1])-4*d,8*d,8*d)} }
  for(const i of leakSel){ const l=S.leaks[i]; if(l){ ctx.beginPath(); ctx.arc(sx(l.x),sy(l.y),10*d,0,7); ctx.strokeStyle=THM.sel; ctx.lineWidth=2*d; ctx.stroke()} }
  for(const [a,b] of MEAS) dimLine(a,b);
  if(mode==='measure'&&draft.length&&cur) dimLine(draft[0],cur);
  for(const g of GUIDES){ ctx.strokeStyle='#0ca678'; ctx.lineWidth=1*d; ctx.setLineDash([3*d,4*d]); poly(g,false); ctx.stroke(); ctx.setLineDash([])} for(const q of TRK){ ctx.strokeStyle='#0ca678'; ctx.lineWidth=1.4*d; const x=sx(q[0]),y=sy(q[1]),r=4*d; ctx.beginPath(); ctx.moveTo(x-r,y);ctx.lineTo(x+r,y);ctx.moveTo(x,y-r);ctx.lineTo(x,y+r); ctx.stroke()}
  if(PT){ for(const it of previewItems()){ const c=CLS_COL[it.cls]||TC; poly(it.fp,true); ctx.fillStyle=c+'40'; ctx.fill(); ctx.strokeStyle=c; ctx.lineWidth=1.6*d; ctx.stroke()} const P=ptPreview(); if(PT.t.zone&&P.length>1){ poly(box2(P[0],P[1]),true); ctx.fillStyle='#1c64f222'; ctx.fill(); ctx.strokeStyle='#1c64f2'; ctx.lineWidth=1.6*d; ctx.stroke()}
    if(P.length>1&&!PT.t.zone){ ctx.strokeStyle=TC; ctx.lineWidth=1.3*d; ctx.setLineDash([6*d,4*d]); poly(P,false); ctx.stroke(); ctx.setLineDash([])} for(const p of PT.pts){ ctx.fillStyle=TC; ctx.fillRect(sx(p[0])-3*d,sy(p[1])-3*d,6*d,6*d)} if((PT.t.close||PT.t.closeTo)&&PT.pts.length>=3){ ctx.strokeStyle='#2b8a3e'; ctx.lineWidth=2*d; ctx.beginPath(); ctx.arc(sx(PT.pts[0][0]),sy(PT.pts[0][1]),7*d,0,7); ctx.stroke()}
    if(PT.bad) for(const p of PT.bad){ ctx.strokeStyle='#e03131'; ctx.lineWidth=2.4*d; ctx.beginPath(); ctx.arc(sx(p[0]),sy(p[1]),9*d,0,7); ctx.stroke()} }
  // an open walk: mark the gap between the last and the first corner
  if(mode==='walk'&&draft.length>=3){ const a=draft[0],b=draft[draft.length-1]; ctx.strokeStyle='#e64980'; ctx.lineWidth=1.4*d; ctx.setLineDash([2*d,5*d]); poly([a,b],false); ctx.stroke(); ctx.setLineDash([]); for(const p of [a,b]){ ctx.beginPath(); ctx.arc(sx(p[0]),sy(p[1]),8*d,0,7); ctx.stroke()} }
  if(xform&&xform.base&&cur&&['mirror','scale'].includes(xform.kind)){ const b=xform.base; ctx.strokeStyle=TC; ctx.lineWidth=1.5*d; if(xform.kind==='mirror'){ poly([b,cur],false); ctx.stroke(); if(Math.hypot(cur[0]-b[0],cur[1]-b[1])>1e-6) for(const it of selItems()){ const c=JSON.parse(JSON.stringify(it)); mirIt(c,b,cur); poly(fpOf(c),true); ctx.stroke()} } else { const f=LOCK.F>0?LOCK.F:1; for(const it of selItems()){ poly(it.fp.map(p=>[b[0]+(p[0]-b[0])*f,b[1]+(p[1]-b[1])*f]),true); ctx.stroke()} } }
  if(AIM&&mouse&&!IN3&&AIM.kind&&(PT||SNAP_MODES.includes(mode)||drag&&(drag.grip||drag.zone))) glyph({kind:AIM.kind,x:AIM.p[0],y:AIM.p[1]});
  else if(IN3&&AIM&&(PT||SNAP_MODES.includes(mode))){ ctx.strokeStyle=TC; ctx.lineWidth=1.4*d; ctx.beginPath(); ctx.arc(sx(AIM.p[0]),sy(AIM.p[1]),5*d,0,7); ctx.stroke()}
  for(const id in S.issues||{}){ const it=S.items.find(i=>i.id===id); if(!it||!it.fp||!it.fp.length) continue; const p=it.fp[0],x=sx(p[0]),y=sy(p[1]); ctx.fillStyle='#e03131'; ctx.beginPath(); ctx.arc(x,y,8*d,0,7); ctx.fill(); ctx.fillStyle='#fff'; ctx.font=`bold ${12*d}px Segoe UI`; ctx.textAlign='center'; ctx.fillText('!',x,y+4*d); ctx.textAlign='left'} }
function dimLine(a,b){ const d=DPR(),x=(sx(a[0])+sx(b[0]))/2,y=(sy(a[1])+sy(b[1]))/2,L=Math.hypot(b[0]-a[0],b[1]-a[1]); ctx.strokeStyle='#7048e8'; ctx.lineWidth=1.6*d; poly([a,b],false); ctx.stroke(); for(const p of [a,b]){ ctx.beginPath(); ctx.arc(sx(p[0]),sy(p[1]),3*d,0,7); ctx.fillStyle='#7048e8'; ctx.fill()} const t=L.toFixed(3)+' m'; ctx.font=`600 ${12*d}px Segoe UI`; const w=ctx.measureText(t).width; ctx.fillStyle=THM.cv; ctx.fillRect(x-w/2-4*d,y-17*d,w+8*d,16*d); ctx.fillStyle='#7048e8'; ctx.fillText(t,x-w/2,y-5*d)}
glyph=function(s){ const d=DPR(),x=sx(s.x),y=sy(s.y),r=6*d; ctx.strokeStyle='#d9480f'; ctx.lineWidth=2*d; ctx.beginPath(); glyphPath(ctx,s.kind,x,y,r); ctx.stroke(); ctx.fillStyle='#d9480f'; ctx.font=(10*d)+'px Segoe UI'; ctx.fillText(({end:'end',int:'intersection',mid:'middle',cen:'centre',quad:'quadrant',perp:'perpendicular',near:'on line',org:'origin'})[s.kind]||s.kind,x+r+3*d,y-r)};
function glyphPath(c,k,x,y,r){ if(k==='end'||k==='org') c.rect(x-r,y-r,2*r,2*r); else if(k==='int'){c.moveTo(x-r,y-r);c.lineTo(x+r,y+r);c.moveTo(x+r,y-r);c.lineTo(x-r,y+r)} else if(k==='mid'){c.moveTo(x,y-r);c.lineTo(x+r,y+r);c.lineTo(x-r,y+r);c.closePath()} else if(k==='cen'){c.moveTo(x+r,y);c.arc(x,y,r,0,7)} else if(k==='quad'){c.moveTo(x,y-r);c.lineTo(x+r,y);c.lineTo(x,y+r);c.lineTo(x-r,y);c.closePath()} else if(k==='near'){c.moveTo(x-r,y-r);c.lineTo(x+r,y-r);c.lineTo(x-r,y+r);c.lineTo(x+r,y+r);c.closePath()} else if(k==='perp'){c.moveTo(x-r,y+r);c.lineTo(x+r,y+r);c.moveTo(x,y+r);c.lineTo(x,y-r)} else {c.moveTo(x-r,y);c.lineTo(x+r,y);c.moveTo(x,y-r);c.lineTo(x,y+r)} }

// ================================================================ levels
function planeZ(){ return PIPE_M.includes(mode)&&mode!=='rack'?(route.length?route[route.length-1][2]:+$('newcl').value||0):pz0()}
function setPlane(z,quiet){ const e=$(PIPE_M.includes(mode)?'newcl':'newz0'); e.value=String(+(+z).toFixed(4)); e.dataset.ok=e.value; TOOLV[e.id]=e.value; if(!quiet) toast('Work level Z = '+(+z).toFixed(3)+' m'); if(window.statusBar) statusBar(); ov3Later(); draw()}
function addLevel(){ askForm('New work level',[{k:'name',l:'Name',d:'Level '+((S.levels||[]).length+1),t:'text'},{k:'z',l:'Z (m)',d:planeZ()}],'Add',v=>{ snapshot(); S.levels=(S.levels||[]).filter(x=>x.name!==v.name).concat([{name:v.name||'Level',z:v.z}]).sort((a,b)=>a.z-b.z); changed(); setPlane(v.z)})}
function delLevel(n){ snapshot(); S.levels=S.levels.filter(x=>x.name!==n); changed()}
"""
