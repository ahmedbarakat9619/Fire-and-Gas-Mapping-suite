# Drawing that thinks along: the class "auto", levels taken from what an item touches, one-click pick of pipes / fittings /
# surfaces (core/smart.py), and size grips on every item: both ends, both sides, diameters, turn, move, continue a pipe.
# Loaded after page_view.py, before page_shell.py.
JS_SMART = r"""
// ================================================================ class "auto": the server decides, with a live preview
const smartPick=()=>autoCls()&&$('newshape').value==='prism', numOr=id=>{const v=$(id).value.trim(); return v===''||isNaN(+v)?undefined:+v};
let CLT=false;   // a level that was typed for the next pipe
const clArgs=()=>({cl:+$('newcl').value||0,...(CLT||!$('autocl').checked?{cl_fixed:true}:{})});
const smartBody=w=>({...pickBody(w),...clArgs(),h:numOr('newh'),z0:numOr('newz0'),stack:$('autorel').checked,levels:$('zdwg').checked,gapleaks:$('gapleaks').checked,fits:$('autofit').checked});
const smartTool=i=>(i.kind==='prism'||i.kind==='vcyl')&&!(TOOLS[mode]&&(TOOLS[mode].opts||[]).some(o=>o.k==='cls'));
async function smartPut(d){ const r=await runCmd('Draw','/api/smart/pick',{...d,holes:d.holes||[],closures:d.closures||[],ctrl:d.ctrl||[],h:numOr('newh'),z0:numOr('newz0'),stack:$('autorel').checked}); if(r) afterPick(r); return r}
async function smartClick(w){ const r=await runCmd('Pick','/api/smart/pick',smartBody(w)); if(r){ CLT=false; afterPick(r)} return r}
function afterPick(r){ if(r.same) return pickOld(r.same); const it=(r.items||[])[0]; if(it) tab(isPipe(it)?'pipe':'surf')}
function pickOld(id){ HIST.drop&&UNDO.length&&UNDO[UNDO.length-1]===plain()&&HIST.drop(); const it=S.items.find(i=>i.id===id); if(!it) return; sel=new Set([id]); showRow(it); renderTable(); draw(); ov3Later(); toast(`Already in the model: ${it.name||id} - it is selected now`)}

// ================================================================ levels of new pipes
async function levelOf(path,od){ const a=clArgs(); CLT=false; if(a.cl_fixed) return {z:a.cl,from:'',why:''}; try{ await flushSave(); return await api('/api/smart/level',{path:path.map(p=>[p[0],p[1]]),od,...a})}catch(e){ return {z:a.cl,from:'',why:''}} }
async function levelTo(r,od){ if(r.levels||!r.path) return; const l=await levelOf(r.path,od); r.path=r.path.map(p=>[p[0],p[1],l.z]); if(l.from){ r.from=l.from; r.why=l.why} }
$('newcl').addEventListener('change',()=>{ if(IDLE_M.includes(mode)&&sel.size||!S||!S.open) return; const v=+$('newcl').value; if(isNaN(v)) return; CLT=true; S.defaults.pipe_cl_z=v; api('/api/settings',{defaults:{pipe_cl_z:v}}).catch(()=>{})});
$('autofit').checked=PREF.autofit!==false; $('autofit').addEventListener('change',e=>{ PREF.autofit=e.target.checked; savePref()});
$('autocl').checked=PREF.autocl!==false; $('autocl').addEventListener('change',e=>{ PREF.autocl=e.target.checked; savePref()});
{ let src=null; const f=refreshSide; refreshSide=function(){ f(); if(S&&S.open&&S.source!==src){ src=S.source; CLT=false; const v=String(+(+S.defaults.pipe_cl_z).toFixed(3)); if(document.activeElement!==$('newcl')){ $('newcl').value=v; TOOLV.newcl=v} } } }

// a changed class brings its usual height with it, unless the height was set by hand
{ const f=setField; setField=function(it,k,v,el){ if(k==='cls'&&(it.kind==='prism'||it.kind==='vcyl')){ const c=String(v).trim(); if(!c||c==='auto') return false; const a=clsH(it.cls),b=clsH(c),h=it.z1-it.z0; const r=f(it,k,v,el); if(r!==false&&a!==undefined&&b!==undefined&&Math.abs(h-a)<1e-4&&it.mode!=='hole'&&c!=='pit') it.z1=r4(it.z0+b); return r} return f(it,k,v,el)} }
{ const f=changed; changed=function(){ for(const i of S.items) if(i.cls==='auto') i.cls='equipment'; return f()} }
// after the class of one item was corrected: offer the same for its look-alikes
const lookKey=i=>{ const F=i.fp||[]; if(!F.length) return ''; const x=F.map(p=>p[0]),y=F.map(p=>p[1]),a=Math.max(...x)-Math.min(...x),b=Math.max(...y)-Math.min(...y); return [i.kind,i.layer,Math.max(a,b).toFixed(1),Math.min(a,b).toFixed(1)].join('|')};
function likeOffer(it,old){ const k=lookKey(it), l=S.items.filter(i=>i!==it&&!i.lock&&!i.candidate&&i.cls===old&&lookKey(i)===k); if(!l.length) return; notify(`${l.length} more item(s) of the same size and layer are "${old}".`,{id:'like',actions:[['Make them "'+it.cls+'" too',()=>{ snapshot('Category'); const h=it.z1-it.z0; for(const i of l) if(S.items.includes(i)){ setField(i,'cls',it.cls); if(i.kind===it.kind&&i.mode!=='hole'&&it.z1) i.z1=r4(i.z0+h)} changed()}]]})}
function setClass(c){ const its=selItems(), one=its.length===1?its[0]:null, old=one&&one.cls; snapshot('Category'); let n=0; for(const i of its) if(setField(i,'cls',c)!==false) n++; if(!n) return HIST.drop(); changed(); if(one&&old!==c) likeOffer(S.items.find(i=>i.id===one.id)||one,old)}

// ================================================================ valves: from the library, sized and turned by the pipe and by the drawing
const VTYPES=()=>REG?REG.types.filter(t=>t.category==='Valves'):[];
const valveBody=(w,k)=>{ const n=nearestPipe(w,Math.max(tolW(16),.05)); return {type:k||PREF.valveT||'v_gate',params:{},x:w[0],y:w[1],rot:0,fit:true,need:true,z:+$('newcl').value||0,fixed_z:!$('autocl').checked,...(n&&n[2].od?{on:n[2].id}:{})}};
addValve=async function(w){ return runCmd('Valve','/api/asset/create',valveBody(w))};
{ const f=optStrip; optStrip=function(){ f(); if(mode!=='valve') return; const g=$('g_opt'); g.innerHTML=`<label>Valve <select id="vtype">${VTYPES().map(t=>`<option value="${t.key}" ${t.key===(PREF.valveT||'v_gate')?'selected':''}>${esc(t.label)}</option>`).join('')}</select></label>`; g.classList.add('on'); if(!REG) regLoad().then(optStrip).catch(()=>{})} }
$('g_opt').addEventListener('change',e=>{ if(e.target.id==='vtype'){ PREF.valveT=e.target.value; savePref(); e.target.blur()} });
{ const f=toolHover; toolHover=function(w,c){ f(w,c); if(mode==='valve'&&!drag) previewOp({url:'/api/asset/create',...valveBody(w)})} }
GUIDE.valve='<b>Click on a pipe, or on the valve drawn in it</b>: size, angle and level come from the pipe, the length from the gap in its lines. Its ends can be dragged afterwards.';

// ================================================================ grips
const FIT_CAT=['Piping','Valves','Piping specials'], pxW=()=>DPR()/V.k;   // metres of one screen pixel
const localBox=it=>{ const a=it.rot*Math.PI/180,c=Math.cos(a),s=Math.sin(a); let u0=1e9,u1=-1e9,v0=1e9,v1=-1e9; for(const p of it.fpx&&it.fpx.fp||it.fp||[]){ const x=p[0]-it.x,y=p[1]-it.y,u=x*c+y*s,v=-x*s+y*c; u0=Math.min(u0,u);u1=Math.max(u1,u);v0=Math.min(v0,v);v1=Math.max(v1,v)} return {u0,u1,v0,v1,c,s,at:(u,v)=>[it.x+u*c-v*s,it.y+u*s+v*c]}};
const angCur=a=>['ew-resize','nesw-resize','ns-resize','nwse-resize'][((Math.round(a/45)%4)+4)%4];
const pipeR=it=>it.kind==='run'||it.kind==='pipe'?it.od/2:0;
function legsOf(it){ if(it.kind==='pipe') return [{a:[it.x1,it.y1],b:[it.x2,it.y2]}]; const o=[],P=it.path||[]; for(let i=1;i<P.length;i++) if(Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1])>1e-6) o.push({a:P[i-1],b:P[i],i:i-1,j:i}); return o}
// where a grip is shown: at least "min" pixels away from the middle, so the grips of a small part do not cover each other
const spread=(half,min)=>Math.max(half,min*pxW());
{ const og=gripsOf; gripsOf=function(it){ let g=og(it); if(it.lock) return g;
   if(it.kind==='run'||it.kind==='pipe'){ const L=legsOf(it); if(!L.length){ if(it.kind==='run'&&(it.path||[]).length){ const p=it.path[0]; g=g.filter(q=>q.t!=='pv'); g.push({t:'cm',c0:[p[0],p[1]],p:[p[0],p[1]],tip:'drag to move'}); for(const [x,y] of [[1,0],[0,1],[-1,0],[0,-1]]) g.push({t:'od',di:1,ax:[p[0],p[1],-y,x],p:[p[0]+x*spread(it.od/2,14),p[1]+y*spread(it.od/2,14)],h0:it.od/2,tip:'diameter: drag',cur:x?'ew-resize':'ns-resize'})} return g}
     const m=L.reduce((a,b)=>Math.hypot(b.b[0]-b.a[0],b.b[1]-b.a[1])>Math.hypot(a.b[0]-a.a[0],a.b[1]-a.a[1])?b:a), k=Math.hypot(m.b[0]-m.a[0],m.b[1]-m.a[1]), t=[(m.b[0]-m.a[0])/k,(m.b[1]-m.a[1])/k], f=k>90*pxW()?.36:.5, c=[m.a[0]+t[0]*k*f,m.a[1]+t[1]*k*f], h=spread(it.od/2,14), an=Math.atan2(t[1],t[0])*180/Math.PI+90;
     for(const s of [1,-1]) g.push({t:'od',di:1,ax:[c[0],c[1],t[0],t[1]],p:[c[0]-t[1]*h*s,c[1]+t[0]*h*s],h0:h,tip:'diameter: drag, it stops at the standard sizes · Alt = any size',cur:angCur(an)});
     for(const q of g) if(q.t==='pmid') q.tip='drag to add a bend · Alt = move this leg sideways';
     const e=(a,b,end)=>{ const l=Math.hypot(b[0]-a[0],b[1]-a[1])||1,u=[(b[0]-a[0])/l,(b[1]-a[1])/l]; g.push({t:'pext',end,u,b0:[b[0],b[1]],p:[b[0]+u[0]*24*pxW(),b[1]+u[1]*24*pxW()],tip:'drag to continue the pipe from here (same size and level)',cur:'copy'})}; if(it.kind==='run'){ e(L[0].b,L[0].a,0); e(L[L.length-1].a,L[L.length-1].b,1)}
     return g}
   if(it.kind==='vcyl'||it.kind==='sphere'){ for(const [x,y] of [[0,1],[-1,0],[0,-1]]) g.push({t:'r',p:[it.x+x*it.r,it.y+y*it.r],tip:'drag to change the radius'}); return g}
   if(it.kind==='valve'){ for(const [k,x,y] of [['lx',1,0],['lx',-1,0],['ly',0,1],['ly',0,-1]]) g.push({t:'vs',di:1,k,sg:x||y,far:k==='lx'?it.x-x*it.lx/2:it.y-y*it.ly/2,p:[it.x+x*spread(it.lx/2,14),it.y+y*spread(it.ly/2,14)],p0:[it.x+x*it.lx/2,it.y+y*it.ly/2],tip:'drag this side',cur:x?'ew-resize':'ns-resize'}); return g}
   if(it.kind!=='asset') return g;
   if(follower(it)){ const F=it.fp||[]; if((it.path||[]).length&&!it.ghost){ const k=thickOf(it); if(k){ const a=it.path[0],b=it.path[1],l=Math.hypot(b[0]-a[0],b[1]-a[1])||1,t=[(b[0]-a[0])/l,(b[1]-a[1])/l],v=+it.params[k],h=spread(v/2,13),c=[a[0]+t[0]*l*.3,a[1]+t[1]*l*.3]; for(const s of [1,-1]) g.push({t:'pw',di:1,k,ax:[c[0],c[1],t[0],t[1]],v0:v,h0:h,p:[c[0]-t[1]*h*s,c[1]+t[0]*h*s],tip:'thickness: drag',cur:angCur(Math.atan2(t[1],t[0])*180/Math.PI+90)})} }
     if(F.length){ const x=F.map(p=>p[0]),y=F.map(p=>p[1]),c=[(Math.min(...x)+Math.max(...x))/2,(Math.min(...y)+Math.max(...y))/2]; if(!g.some(q=>q.t==='cm')) g.push({t:'cm',c0:c,p:c,tip:'drag to move'})} return g}
   g=g.filter(q=>q.t!=='asz'); const B=localBox(it); if(!(B.u1>B.u0)) return g; const ty=LT(it.asset)||{}, fit=FIT_CAT.includes(ty.category), um=(B.u0+B.u1)/2, vm=(B.v0+B.v1)/2, hu=(B.u1-B.u0)/2, hv=(B.v1-B.v0)/2, gu=spread(hu,17), gv=spread(hv,17);
   if(!fit&&it.params.D!==undefined&&Math.abs(hu-hv)<.002&&Math.hypot(um,vm)<.002){ for(const [x,y] of [[1,0],[0,1],[-1,0],[0,-1]]) g.push({t:'xq',di:1,r0:hu,h0:gu,p:[it.x+x*gu,it.y+y*gu],tip:'drag to change the diameter · the centre stays',cur:x?'ew-resize':'ns-resize'}); return g}
   for(const s of [-1,1]) g.push({t:'xe',sg:s,fit,B,vm,p:B.at(um+s*gu,vm),p0:B.at(um+s*hu,vm),far:B.at(um-s*hu,vm),dir:[B.c*s,B.s*s],tip:fit?'end: drag it to its place, the other end stays (any angle)':'length: drag · the other end stays',cur:fit?'crosshair':angCur(it.rot)});
   if(it.asset==='reducer'){ const od=k=>+it.params[k==='dn'?'od1':'od2']||odOf(+it.params[k]); for(const s of [1,-1]) for(const [k,u,o] of [['dn',B.u0,0],['dn2',B.u1,+it.params.off||0]]){ const r=od(k)/2, h=spread(r,11), q=B.at(u-(k==='dn'?-1:1)*Math.min(hu*.25,9*pxW()),o); g.push({t:'xr',di:1,k,o,sg:s,u,B,r0:r,h0:h,p:[q[0]-B.s*h*s,q[1]+B.c*h*s],tip:(k==='dn'?'diameter 1':'diameter 2')+': drag · Alt = any size',cur:angCur(it.rot+90)})} }
   else for(const s of [-1,1]) g.push({t:'xs',di:1,sg:s,fit,B,um,vm,hv,p:B.at(um,vm+s*gv),p0:B.at(um,vm+s*hv),tip:fit?'size across: drag':'width: drag · the other side stays',cur:angCur(it.rot+90)});
   return g} }
const thickOf=it=>['t','tw','w','W','B'].find(k=>it.params&&+it.params[k]>0&&LT(it.asset)&&LT(it.asset).params.some(p=>p.k===k&&p.t==='len'));
const odOf=dn=>{ const p=REG&&(REG.dn||{})[dn]; if(p) return p; let b=0,bd=1e9; for(const v of Object.values(NPS)){ const d=Math.abs(v*1000-dn*1.05); if(d<bd){bd=d;b=v}} return b};
const nearNps=(od,tol)=>{ let b=null,bd=tol; for(const [k,v] of Object.entries(NPS)){ const d=Math.abs(v-od); if(d<=bd){bd=d;b=k}} return b};
// a dragged diameter: the nearest standard size; Alt = exactly the cursor (or the drawn edge under it)
function dragOD(d,alt){ const n=nearNps(d,alt?.001:1e9); return n?{od:NPS[n],n}:{od:Math.max(.01,r4(d)),n:''}}
const gripAim=(g,c)=>{ const st=AIM&&AIM.snap&&(strong(AIM.kind)||AIM.kind==='near'); return st||!g.p0?c:[c[0]+g.p0[0]-g.p[0],c[1]+g.p0[1]-g.p[1]]};   // offset grips move by the distance dragged
const magnet=(o,u,c,free)=>{ const x=c[0]-o[0],y=c[1]-o[1],l=x*u[0]+y*u[1],k=x*-u[1]+y*u[0]; return !free&&l>0&&(Math.abs(k)<Math.tan(4*Math.PI/180)*l||Math.abs(k)<6*pxW())?[o[0]+u[0]*l,o[1]+u[1]*l]:c};
{ const oa=applyGrip; applyGrip=function(g,c,straight,alt){ const it=g.it, st=t=>{ $('status').textContent=t; g.lbl=t}; if(!g.g0) g.g0=g.p.slice(); const near=AIM&&AIM.snap&&(strong(AIM.kind)||AIM.kind==='near'), firm=AIM&&AIM.kind&&strong(AIM.kind);
   if(g.t==='od'){ const d=Math.abs(-(c[0]-g.ax[0])*g.ax[3]+(c[1]-g.ax[1])*g.ax[2]), r=near?d:it0(g,it).od/2+d-g.h0, q=dragOD(2*Math.max(r,.003),alt); const D=it.bend>0&&it.od>0?it.bend/it.od:0, old=it.nps; it.od=q.od; it.nps=q.n||'OD '+(q.od*1000).toFixed(0)+' mm'; if(D) it.bend=r4(D*it.od); if(old&&it.name.endsWith(' '+old)) it.name=it.name.slice(0,-old.length)+it.nps; it.fp=fpOf(it); return st(`${it.nps} · OD ${(it.od*1000).toFixed(1)} mm`)}
   if(g.t==='pext'){ if(!g.add){ g.add=1; const P=it.path, q=[...P[g.end?P.length-1:0]]; g.end?P.push(q):P.unshift(q)} const P=it.path,i=g.end?P.length-1:0,u=[c[0]-g.b0[0],c[1]-g.b0[1]]; let p=c; if(!firm&&!alt){ const L=Math.hypot(...u); let a=Math.atan2(u[1],u[0])-Math.atan2(g.u[1],g.u[0]); const k=Math.round(a/(Math.PI/4))*Math.PI/4; if(straight||Math.abs(a-k)<.12){ const t=Math.atan2(g.u[1],g.u[0])+k,l=L*Math.cos(a-k); p=[g.b0[0]+l*Math.cos(t),g.b0[1]+l*Math.sin(t)]} } P[i][0]=r4(p[0]); P[i][1]=r4(p[1]); it.fp=fpOf(it); return st(`+ ${Math.hypot(p[0]-g.b0[0],p[1]-g.b0[1]).toFixed(3)} m`)}
   if(g.t==='pmid'&&alt&&!g.leg&&it.path){ g.t='pleg'; g.leg=[it.path[g.i].slice(),it.path[g.j].slice()]}
   if(g.t==='pleg'){ const [a,b]=g.leg,L=Math.hypot(b[0]-a[0],b[1]-a[1])||1,n=[-(b[1]-a[1])/L,(b[0]-a[0])/L],d=(c[0]-a[0])*n[0]+(c[1]-a[1])*n[1]; for(const [i,q] of [[g.i,a],[g.j,b]]){ it.path[i][0]=r4(q[0]+n[0]*d); it.path[i][1]=r4(q[1]+n[1]*d)} it.fp=fpOf(it); return st('leg moved '+d.toFixed(3)+' m')}
   if((g.t==='pv'||g.t==='e1'||g.t==='e2')&&!firm&&!straight&&(it.kind==='run'||it.kind==='pipe')){ const L=legsOf(it), P=it.path, f=g.t==='e1'||g.t==='pv'&&g.i===0, l=g.t==='e2'||g.t==='pv'&&g.i===P.length-1; if(!g.o&&(f||l)&&L.length){ const q=f?L[0]:L[L.length-1],o=f?q.b:q.a,e=f?q.a:q.b,n=Math.hypot(e[0]-o[0],e[1]-o[1]); g.o=[[o[0],o[1]],[(e[0]-o[0])/n,(e[1]-o[1])/n]]} if(g.o) c=magnet(g.o[0],g.o[1],c,alt); oa(g,c,straight,alt); if(g.o) st(`leg ${Math.hypot(c[0]-g.o[0][0],c[1]-g.o[0][1]).toFixed(3)} m`); return}
   if(g.t==='vs'){ const i=g.k==='lx'?0:1,v=near?c[i]:g.p0[i]+c[i]-g.g0[i], w=Math.max(.02,(v-g.far)*g.sg); it[g.k]=r4(w); it[i?'y':'x']=r4(g.far+g.sg*w/2); it.fp=fpOf(it); return st(`${w.toFixed(3)} m`)}
   if(g.t==='pw'){ const d=Math.abs(-(c[0]-g.ax[0])*g.ax[3]+(c[1]-g.ax[1])*g.ax[2]), q=near?2*d:g.v0+2*(d-g.h0), v=Math.max(.01,near||alt?r4(q):Math.round(q*100)/100); it.params={...it.params,[g.k]:v}; delete it.fpx; it.fp=fpOf(it); return st(`thickness ${v.toFixed(3)} m`)}
   if(g.t==='xe'){ let p=gripAim(g,c); const l=(p[0]-g.far[0])*g.dir[0]+(p[1]-g.far[1])*g.dir[1]; if(!g.fit&&!alt) p=[g.far[0]+g.dir[0]*Math.max(l,.02),g.far[1]+g.dir[1]*Math.max(l,.02)]; else if(straight){ const L=Math.hypot(p[0]-g.far[0],p[1]-g.far[1]),t=Math.round(Math.atan2(p[1]-g.far[1],p[0]-g.far[0])/(Math.PI/12))*Math.PI/12; p=[g.far[0]+L*Math.cos(t),g.far[1]+L*Math.sin(t)]} else p=magnet(g.far,g.dir,p,firm||g.fit&&alt); p=p.map(r5); return gripReq(g,g.sg>0?{a:g.far,b:p}:{a:p,b:g.far},st,`${Math.hypot(p[0]-g.far[0],p[1]-g.far[1]).toFixed(3)} m · ${((Math.atan2((p[1]-g.far[1])*g.sg,(p[0]-g.far[0])*g.sg)*180/Math.PI+360)%360).toFixed(1)}°`)}
   if(g.t==='xq'){ const d=Math.hypot(c[0]-it.x,c[1]-it.y), r=near?d:g.r0+d-g.h0, w=Math.max(.02,alt||near?r4(2*r):Math.round(2*r*100)/100); return gripReq(g,{w},st,`Ø ${w.toFixed(3)} m`)}
   if(g.t==='xs'){ const B=g.B,p=gripAim(g,c),v=(-(p[0]-it.x)*B.s+(p[1]-it.y)*B.c); if(g.fit){ let w=Math.max(.01,2*Math.abs(v-g.vm)); return gripReq(g,{w:r4(w)},st,`${w.toFixed(3)} m across`)} const w=Math.max(.02,(v-(g.vm-g.sg*g.hv))*g.sg), m=g.vm-g.sg*g.hv+g.sg*w/2; return gripReq(g,{w:r4(w),a:B.at(B.u0,m).map(r5),b:B.at(B.u1,m).map(r5)},st,`${w.toFixed(3)} m wide`)}
   if(g.t==='xr'){ const B=g.B,v=Math.abs(-(c[0]-it.x)*B.s+(c[1]-it.y)*B.c-g.o), r=near?v:g.r0+v-g.h0, q=dragOD(2*Math.max(r,.003),alt), o=g.k==='dn'?'od1':'od2', P={[o]:q.n?0:q.od}, dn=dnOf(q.od); if(dn) P[g.k]=dn; return gripReq(g,{params:P,a:B.at(B.u0,0).map(r5),b:B.at(B.u1,0).map(r5)},st,q.n?q.n+` · OD ${(q.od*1000).toFixed(0)} mm`:`OD ${(q.od*1000).toFixed(0)} mm`)}
   if(g.t==='c'&&it.kind==='asset'&&ONPIPE.includes((LT(it.asset)||{}).category)&&!alt){ const n=nearestPipe(c,Math.max(8*pxW(),.02)); if(n&&n[2].od) c=n[1]}
   return oa(g,c,straight,alt)} }
const it0=(g,it)=>g.keep||(g.keep={od:it.od}), dnOf=od=>{ let b=0,bd=1e9; for(const [k,v] of Object.entries(REG&&REG.dn||{})){ const d=Math.abs(v-od); if(d<bd){bd=d;b=+k}} return b};
function gripReq(g,q,st,t){ g.req={id:g.it.id,...q}; st(t); previewOp({url:'/api/asset/fit',...g.req})}
async function gripSend(d){ const r=await runCmd('Resize','/api/asset/fit',d.grip.req); if(!r) draw(); return r}
// the edge line of a selected pipe is a grip along its whole length: drag it outwards = larger diameter
{ const f=gripAt; gripAt=function(w){ const g=f(w); if(g) return g; const it=gripItem(); if(!it||it.lock||!(it.kind==='run'||it.kind==='pipe')||it.od<16*pxW()) return null; for(const l of legsOf(it)){ const k=Math.hypot(l.b[0]-l.a[0],l.b[1]-l.a[1]),t=[(l.b[0]-l.a[0])/k,(l.b[1]-l.a[1])/k],s=(w[0]-l.a[0])*t[0]+(w[1]-l.a[1])*t[1],v=-(w[0]-l.a[0])*t[1]+(w[1]-l.a[1])*t[0]; if(s<0||s>k||Math.abs(Math.abs(v)-it.od/2)>4.5*pxW()) continue; const sg=v<0?-1:1; return {t:'od',di:1,it,ax:[l.a[0],l.a[1],t[0],t[1]],p:[l.a[0]+t[0]*s-t[1]*sg*it.od/2,l.a[1]+t[1]*s+t[0]*sg*it.od/2],h0:it.od/2,tip:'pipe edge: drag to change the diameter · Alt = any size',cur:angCur(Math.atan2(t[1],t[0])*180/Math.PI+90)}} return null} }
// ================================================================ ends of a pipe: one handle to lengthen and shorten, along the pipe
// The end follows the raw cursor on the line of the pipe, so the many snap points of a drawing do not catch it; a drawn line
// within a few pixels still does. Pulled back past a bend it eats the bend; far off the line (or with Alt) it turns the last leg.
const realPipe=i=>i.kind==='run'||i.kind==='pipe';
const pipeEnds=it=>{ const P=it.kind==='pipe'?[[it.x1,it.y1,it.z],[it.x2,it.y2,it.z]]:(it.path||[]), o=[]; if(it.lock||!legsOf(it).length) return o; for(const end of [0,1]){ let Q=P.map(q=>[q[0],q[1],q[2]]); if(!end) Q.reverse(); const e=Q[Q.length-1]; let k=Q.length-1; while(k>0&&Math.hypot(Q[k-1][0]-e[0],Q[k-1][1]-e[1])<1e-6) k--; if(!k) continue; const a=Q[k-1],l=Math.hypot(e[0]-a[0],e[1]-a[1]); o.push({end,Q,k,e,l,u:[(e[0]-a[0])/l,(e[1]-a[1])/l]})} return o};
function endPath(E,w,free){ const {Q,k,e,u,l}=E, px=pxW(), a=Q[k-1], tail=Q.slice(k), put=(n,x,y)=>[...Q.slice(0,n).map(q=>q.slice()),...tail.map(q=>[r4(x),r4(y),q[2]])];
  const s=(w[0]-a[0])*u[0]+(w[1]-a[1])*u[1], v=Math.abs(-(w[0]-a[0])*u[1]+(w[1]-a[1])*u[0]);
  if(free) return {P:put(k,w[0],w[1]),free:1};
  let best=null; for(let i=1;i<k;i++){ const [d,f]=segD(w[0],w[1],Q[i-1],Q[i]); if(!best||d<=best[0]) best=[d,f,i]}   // the legs before the last one
  if(best&&best[0]<Math.max(40*px,(E.od||0)*.75)&&(s<0?true:best[0]<v-4*px)){ const [,f,i]=best, b=Q[i-1], L=Math.hypot(Q[i][0]-b[0],Q[i][1]-b[1])||1, t=Math.max(Math.hypot(f[0]-b[0],f[1]-b[1]),Math.min(L,2*px))/L, z=tail.length>1?tail[0][2]:b[2]+t*(Q[i][2]-b[2]); const R=[...Q.slice(0,i).map(q=>q.slice()),[r4(b[0]+t*(Q[i][0]-b[0])),r4(b[1]+t*(Q[i][1]-b[1])),r4(z)]]; if(tail.length>1) for(const q of tail.slice(1)) R.push([R[R.length-1][0],R[R.length-1][1],q[2]]); return {P:R}}
  if(s>0&&v>Math.max(45*px,Math.tan(25*Math.PI/180)*s)) return {P:put(k,w[0],w[1]),free:1};
  let t=s; const q=AIM&&AIM.snap; if(q){ const d=(q.x-a[0])*u[0]+(q.y-a[1])*u[1]; if(Math.abs(d-s)<7*px&&!(Math.abs(d-l)<4*px&&Math.abs(s-l)>2*px)) t=d}
  t=Math.max(t,Math.min(l,2*px)); const R=put(k,a[0]+u[0]*t,a[1]+u[1]*t); if(Math.abs(tail[0][2]-a[2])>1e-6&&tail.length===1) R[k][2]=r4(a[2]+(tail[0][2]-a[2])*t/l); return {P:R}}
const planLen=P=>{ let n=0; for(let i=1;i<P.length;i++) n+=Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1],(P[i][2]||0)-(P[i-1][2]||0)); return n};
function endPut(it,E,R){ const P=E.end?R.P:R.P.slice().reverse(); if(it.kind==='pipe'){ const a=P[0],b=P[P.length-1]; it.x1=a[0];it.y1=a[1];it.x2=b[0];it.y2=b[1]} else it.path=P; it.fp=fpOf(it)}
{ const og=gripsOf; gripsOf=function(it){ const g=og(it); if(it.kind!=='run'&&it.kind!=='pipe') return g; const H=pipeEnds(it); if(!H.length) return g;
   const out=g.filter(q=>!(q.t==='e1'||q.t==='e2'||q.t==='pv'&&it.path&&H.some(E=>Math.hypot(it.path[q.i][0]-E.e[0],it.path[q.i][1]-E.e[1])<1e-6)));
   for(const E of H){ E.od=it.od; out.push({t:'pend',E,end:E.end,z:E.e[2],i:E.end?(it.path||[0,0]).length-1:0,p:[E.e[0],E.e[1]],tip:'end of the pipe: drag to make it shorter or longer · Alt = any direction',cur:angCur(Math.atan2(E.u[1],E.u[0])*180/Math.PI)})} return out};
  const oa=applyGrip; applyGrip=function(g,c,straight,alt){ const it=g.it, w=mouse||c;
   if(g.t==='pext'&&!g.add){ const s=(w[0]-g.b0[0])*g.u[0]+(w[1]-g.b0[1])*g.u[1], v=Math.abs(-(w[0]-g.b0[0])*g.u[1]+(w[1]-g.b0[1])*g.u[0]); g.E=g.E||pipeEnds(it).find(E=>E.end===g.end); if(g.E&&!alt&&!(s>0&&v>Math.max(12*pxW(),Math.tan(12*Math.PI/180)*s))){ g.E.od=it.od; if(!g.wo) g.wo=[g.p[0]-g.b0[0],g.p[1]-g.b0[1]]; return endMove(g,it,[w[0]-g.wo[0],w[1]-g.wo[1]],false)} if(g.moved) endPut(it,g.E,{P:g.E.Q.map(q=>q.slice())})}
   if(g.t==='pend') return endMove(g,it,alt?[c[0],c[1]]:w,alt); return oa(g,c,straight,alt)};
  const endMove=(g,it,w,free)=>{ const R=endPath(g.E,w,free), n=planLen(R.P), d=n-planLen(g.E.Q); g.moved=1; endPut(it,g.E,R); g.lbl=`${n.toFixed(3)} m (${d<0?'−':'+'}${Math.abs(d).toFixed(3)})`; $('status').textContent=g.lbl} }
// a pipe picked together with its valves and flanges still shows the grips of the pipe
{ const f=gripItem; gripItem=function(){ if(sel.size<2||!S) return f(); const L=S.items.filter(i=>sel.has(i.id)), P=L.filter(realPipe); return P.length===1&&!P[0].candidate&&L.every(i=>i===P[0]||i.cls==='valve'||i.kind==='asset'&&FIT_CAT.includes((LT(i.asset)||{}).category))?P[0]:null} }
{ const f=gripsOf; gripsOf=function(it){ const g=f(it); return sel.size>1&&sel.has(it.id)?g.filter(q=>q.t!=='cm'&&q.t!=='rot'):g} }
// the whole cut edge at the end of a pipe is the handle, not only the square in its middle
{ const f=gripAt; gripAt=function(w){ const it=gripItem(), g=f(w); if(!it||!realPipe(it)||it.lock||g&&g.t!=='od'&&g.t!=='pmid') return g; const h=it.od/2, px=pxW(); if(h<8*px) return g; for(const q of gripsOf(it)) if(q.t==='pend'){ const u=q.E.u,s=(w[0]-q.p[0])*u[0]+(w[1]-q.p[1])*u[1],v=Math.abs(-(w[0]-q.p[0])*u[1]+(w[1]-q.p[1])*u[0]); if(Math.abs(s)<7*px&&v<h+4*px){ q.it=it; q.off=1; return q} } return g} }
// right after a pick the ends can be pulled without leaving the pick tool
const QUICK=['pick','tpipe','pipe2e'], quickEnd=w=>{ if(!QUICK.includes(mode)||!S||!S.open||pipeP1) return null; const g=gripAt(w); return g&&(g.t==='pend'||g.t==='pext')?g:null};
cv.addEventListener('pointerdown',e=>{ if(e.button!==0||drag||!QUICK.includes(mode)) return; const w=ptXY(e), g=quickEnd(w); if(g){ drag={x:e.clientX,y:e.clientY,w,shift:e.shiftKey,alt:e.altKey,button:0,grip:g,snap0:plain()}; ghostOff()} });
cv.addEventListener('pointerup',()=>{ if(drag&&drag.grip&&drag.moved&&QUICK.includes(mode)) justDragged=true},true);
cv.addEventListener('pointermove',e=>{ if(!drag&&QUICK.includes(mode)&&!e.buttons){ const g=quickEnd(ptXY(e)); if(g){ cv.style.cursor=g.cur||'move'; $('status').textContent=g.tip||''; ghostOff()} else if(cv.style.cursor!=='crosshair') cv.style.cursor='crosshair'} });
{ const f=toolHover; toolHover=function(w,c){ f(w,c); if(mode==='pipe2e'&&!drag) pipe2eHover(w)} }
{ const f=paintCad; paintCad=function(cur){ f(cur); paintP2e(cur)} }
// the value next to the cursor while a grip is dragged
{ const f=paintCad; paintCad=function(cur){ f(cur); if(drag&&drag.grip&&drag.moved&&drag.grip.lbl&&mouse&&!(GMSG&&drag.grip.req)) tag(drag.grip.lbl,sx(mouse[0])+16*DPR(),sy(mouse[1])-16*DPR(),'#0284c7')} }

// ================================================================ take a level from another item
let LVP=null; async function levelFrom(){ if(!sel.size) return toast('Select the item(s) to move up or down first',true); const ids=[...sel]; await setMode('select'); sel=new Set(ids); LVP=ids; renderTable(); draw(); guide('Click the item to take the level from. <kbd>Esc</kbd> = cancel.')}
function levelAsk(it,e){ const ids=LVP; LVP=null; setGuide(); if(!it) return toast('No item there'); sel=new Set(ids); const [a,b]=zr(it), its=selItems().filter(i=>!i.lock), pipes=its.length&&its.every(i=>isPipe(i)||i.kind==='asset'&&FIT_CAT.includes((LT(i.asset)||{}).category)), cl=it.kind==='run'?(it.path[0]||[0,0,0])[2]:isPipe(it)||it.kind==='asset'?it.z:(a+b)/2;
  const go=(z,how)=>{ snapshot('Level from '+it.name); let n=0; for(const i of its){ const [p,q]=zr(i), dz=how==='cl'?z-(i.kind==='run'?i.path[0][2]:i.kind==='prism'||i.kind==='vcyl'?(p+q)/2:i.z):z-p; if(i.parent&&i.mode!=='hole'){ i.parent=''; i.mode='solid'} moveIt(i,0,0,dz); n++} n?changed():HIST.drop(); toast(n+' item(s) set from '+it.name+' - Ctrl+Z to undo')};
  const m=[['Level from '+it.name], ['Stand on its top',()=>go(b),b.toFixed(2)],['Same bottom',()=>go(a),a.toFixed(2)],['Same centre line',()=>go(cl,'cl'),cl.toFixed(2)]]; menuAt(e,pipes?[m[0],m[3],m[1],m[2]]:m); renderTable(); draw()}
cv.addEventListener('pointerdown',e=>{ if(!LVP||e.button!==0) return; e.stopImmediatePropagation(); e.preventDefault(); const w=evW(e), it=itemAt(w,i=>!LVP.includes(i.id)); levelAsk(it,e)},true);
document.addEventListener('keydown',e=>{ if(LVP&&e.key==='Escape'){ LVP=null; setGuide(); e.stopImmediatePropagation()} },true);
// one level for a pipe and everything connected to it
const clOf=i=>i.kind==='run'?i.path[0][2]:i.z, flatRun=i=>i.kind!=='run'||i.path.every(p=>Math.abs(p[2]-i.path[0][2])<1e-6);
async function runMates(one){ await flushSave(); const j=await api('/api/select',{how:'run',ids:[one.id],plan:true}); return S.items.filter(i=>j.ids.includes(i.id)&&i.id!==one.id&&!i.lock&&flatRun(i)&&(isPipe(i)||i.kind==='asset'&&FIT_CAT.includes((LT(i.asset)||{}).category))&&Math.abs(clOf(i)-clOf(one))>1e-4)}
async function levelRun(id){ const one=typeof id==='string'?S.items.find(i=>i.id===id):selItems().find(i=>i.kind==='run'||i.kind==='pipe'); if(!one) return toast('Select a pipe first',true); try{ const l=await runMates(one), z=clOf(one); if(!l.length) return toast('Everything connected to this pipe is at its level'); snapshot('Level of the connected run'); LVQ=1; for(const i of l) setField(i,'cl',z); LVQ=0; changed(); toast(`${l.length} connected item(s) set to CL ${z.toFixed(2)} m - Ctrl+Z to undo`)}catch(e){ LVQ=0} }
// a pipe got another level: offer to take the valves, fittings and pipes connected to it along
let LVQ=0, LVT=0; { const f=setField; setField=function(it,k,v,el){ const r=f(it,k,v,el); if((k==='cl'||k==='z')&&!LVQ&&r!==false&&sel.size===1&&sel.has(it.id)&&flatRun(it)&&(it.kind==='run'||it.kind==='pipe')){ clearTimeout(LVT); LVT=setTimeout(async()=>{ const o=S.items.find(i=>i.id===it.id); if(!o) return; try{ const l=await runMates(o); if(l.length) notify(`${l.length} connected valve(s), fitting(s) or pipe(s) are at another level than ${o.name}.`,{id:'lvrun',actions:[['Set them to CL '+clOf(o).toFixed(2)+' m',()=>levelRun(o.id)]]})}catch(e){} },500)} return r} }

// ================================================================ options that are rarely needed
const PICK0=GUIDE.pick;
function advToggle(){ PREF.adv=!PREF.adv; savePref(); advShow()} function advShow(){ $('ctx').classList.toggle('advon',!!PREF.adv); $('ctxadv').textContent=PREF.adv?'⋯ less':'⋯ options'; ctxFit()}
$('ctx').classList.toggle('advon',!!PREF.adv);
MODE_T.pick='Smart pick'; TOOLS.pick.guide=()=>smartPick()?GUIDE.pick:PICK0; GUIDE.pick='<b>Move over the drawing and click</b>: a pipe, valve, flange, reducer, tank, foundation or slab is recognised, with its size, angle and level. Orange = what the click will make. Wrong class? Change it in the bar under the item: the same shapes follow.';
MODE_T.valve='Insert valve'; MODE_T.lib_pt='Place';
Object.assign(FG,{smart:{pick:smartClick,level:levelOf,levelFrom,levelRun,setClass}});
"""
