# What the drawing tool shows and from where: the cached DXF layer, grid, item look per state, display modes, Z slice,
# hover shared by every view, the view cube, orthographic / elevation / section views, frame rate.
# Only looks and camera live here; geometry stays in core/. Loaded after page_ws.py.
JS_VIEW = r"""
// ================================================================ which items are on screen
const HIDI=new Set(), ZS={on:false,lo:0,hi:0,a:0,b:0};   // HIDI = hidden one by one (a view setting, not saved in the model)
const zRange=()=>ZS.on?[ZS.lo-1e-4,ZS.hi+1e-4]:null;
const zIn=z=>!ZS.on||z>=ZS.lo-1e-4&&z<=ZS.hi+1e-4;
function zShow(it){ if(!ZS.on) return true; const [a,b]=zr(it); return b>ZS.lo+1e-4&&a<ZS.hi-1e-4||a===b&&zIn(a)}
const hid=(it,solid)=>HIDE.has(it.cls)||HIDI.has(it.id)||!solid&&!zShow(it);   // the 3D view cuts at the slice itself
function visChanged(){ draw(); if(view!=='2d'){ if(BUF) buildMesh(false); kick()} }
if(!PREF.disp) PREF.disp='shade';
const DISP=[['shade','Shaded + edges'],['wire','Wireframe'],['xray','X-ray'],['occ','By occlusion']];
const OCCC={solid:'#f76707',porous:'#1098ad',pass:'#868e96','null':'#4263eb',pend:'#9c36b5'}, dispMode=()=>PREF.disp;
function setDisp(m){ PREF.disp=m; savePref(); if(m==='shade') $('edges3').checked=true; $('occleg').style.display=m==='occ'?'flex':'none'; visChanged(); if(window.shellSync) shellSync()}
const dispCol=it=>PREF.disp==='occ'?(it.candidate?OCCC.pend:OCCC[occOf(it)]||OCCC.solid):colOf(it);
const INKC=new Map(); function inkOf(it){ const c=dispCol(it), k=THM.cv+c; let v=INKC.get(k); if(!v){ if(INKC.size>500) INKC.clear(); v=PREF.ac===false?c:readable(c,THM.cv,1.9); INKC.set(k,v)} return v}
const isCross=byDrag=>PREF.selhow==='in'?false:PREF.selhow==='cross'?true:byDrag;

// ================================================================ the drawing under the model: a bitmap that is moved while
// panning / zooming and drawn sharp again when the view rests (large files: in small parts, so nothing stops)
let ULC=null, ULB=null, ULJ=null, ULT=0, ULSPARE=null; const ULM=.2;   // margin around the window
function ulKey(){ return [JSON.stringify(S.roles),PREF.cad,PREF.ac!==false,SOLO,document.documentElement.dataset.theme,$('showtx').checked].join('|')}
function ulChunks(key){ if(ULC&&ULC.g===G&&ULC.key===key) return ULC; const by=new Map(), b=geoBB||[0,0,1,1], N=10, cw=(b[2]-b[0])/N||1, ch=(b[3]-b[1])/N||1; let seg=0;
  for(const [li,f] of G.polys){ const l=G.layers[li]; if(!layerOn(l)) continue; const r=S.roles[l]||'auto', raw=PREF.cad&&G.colors&&G.colors[l]?G.colors[l]:ROLE_COL[r], c=PREF.ac===false?raw:readable(raw,THM.cv,r==='annotation'&&!PREF.cad?1.35:3), z=r==='annotation'?0:r==='auto'?1:2;
    let x0=f[0],x1=f[0],y0=f[1],y1=f[1]; for(let i=2;i<f.length;i+=2){ const x=f[i],y=f[i+1]; if(x<x0)x0=x; else if(x>x1)x1=x; if(y<y0)y0=y; else if(y>y1)y1=y}
    const k=z+c+Math.floor(((x0+x1)/2-b[0])/cw)+','+Math.floor(((y0+y1)/2-b[1])/ch); let q=by.get(k); if(!q||q.n>6000){ if(q) by.set(k+'#'+by.size,q); q={c,z,p:new Path2D(),b:[x0,y0,x1,y1],n:0}; by.set(k,q)}
    q.p.moveTo(f[0],f[1]); for(let i=2;i<f.length;i+=2) q.p.lineTo(f[i],f[i+1]); q.n+=f.length/2; seg+=f.length/2; if(x0<q.b[0])q.b[0]=x0; if(y0<q.b[1])q.b[1]=y0; if(x1>q.b[2])q.b[2]=x1; if(y1>q.b[3])q.b[3]=y1}
  return ULC={g:G,key,seg,l:[...new Set(by.values())].sort((a,b)=>a.z-b.z||(a.c<b.c?-1:1))}}
function ulStart(key){ const w=Math.ceil(W()*(1+2*ULM)), h=Math.ceil(H()*(1+2*ULM)), c=ULSPARE||document.createElement('canvas'); ULSPARE=null; if(c.width!==w||c.height!==h){ c.width=w; c.height=h} const g=c.getContext('2d'); g.setTransform(1,0,0,1,0,0); g.clearRect(0,0,w,h);
  if(ULJ) ULSPARE=ULJ.c; const k=V.k, x0=V.cx-w/2/k, y0=V.cy-h/2/k; ULJ={c,g,w,h,key,G,cx:V.cx,cy:V.cy,k,i:0,box:[x0,y0,x0+w/k,y0+h/k],l:ulChunks(key).l}}
// one part: at most `seg` line pieces. true = finished
function ulStep(seg){ const J=ULJ,g=J.g,B=J.box,d=DPR(); g.setTransform(J.k,0,0,-J.k,J.w/2-J.cx*J.k,J.h/2+J.cy*J.k); g.lineWidth=d/J.k; let n=0;
  while(J.i<J.l.length&&n<seg){ const q=J.l[J.i++]; if(q.b[0]>B[2]||q.b[2]<B[0]||q.b[1]>B[3]||q.b[3]<B[1]) continue; g.strokeStyle=q.c; g.stroke(q.p); n+=q.n}
  if(J.i<J.l.length) return false;
  if($('showtx').checked&&TX.length){ g.fillStyle=PREF.ac===false?'#8a94a0':readable('#8a94a0',THM.cv,3); g.textBaseline='alphabetic'; for(const [t,x,y,h,rot,lay] of TX){ const ph=h*J.k; if(ph<4||lay&&!layerOn(lay)||x<B[0]-500/J.k||x>B[2]||y<B[1]-60/J.k||y>B[3]+60/J.k) continue; g.setTransform(1,0,0,1,(x-J.cx)*J.k+J.w/2,J.h/2-(y-J.cy)*J.k); g.rotate(-rot*Math.PI/180); g.font=Math.min(ph,60)+'px Segoe UI'; g.fillText(t,0,0)} }
  if(ULB) ULSPARE=ULB.c; ULB=J; ULJ=null; return true}
function ulLater(){ clearTimeout(ULT); ULT=setTimeout(()=>{ if(!G||!S||view==='3d') return; ulStart(ulKey()); const go=()=>{ if(!ULJ||view==='3d') return; if(ulStep(14000)) drawTop(); else requestAnimationFrame(go)}; go()},ULC&&ULC.seg>150000?140:80)}
function paintUnder(d){ const key=ulKey(), k=[V.cx,V.cy,V.k,W(),H(),key,PREF.under,PREF.gridv!==false,PREF.grid,PREF.gridStep,ULB&&[ULB.cx,ULB.cy,ULB.k]].join('|'); if(k===UKEY&&(!ULB||ULB.G===G)) return;
  let B=ULB; const ok=B&&B.G===G&&B.key===key, rest=ok&&B.cx===V.cx&&B.cy===V.cy&&B.k===V.k&&B.w===Math.ceil(W()*(1+2*ULM))&&B.h===Math.ceil(H()*(1+2*ULM));
  if(!rest){ if(!ok||ulChunks(key).seg<20000){ clearTimeout(ULT); ulStart(key); while(!ulStep(1e9)); B=ULB} else ulLater()}
  UKEY=[V.cx,V.cy,V.k,W(),H(),key,PREF.under,PREF.gridv!==false,PREF.grid,PREF.gridStep,[ULB.cx,ULB.cy,ULB.k]].join('|');
  ctx.setTransform(1,0,0,1,0,0); ctx.globalAlpha=1; ctx.fillStyle=THM.cv; ctx.fillRect(0,0,W(),H()); paintGrid(d);
  const s=V.k/B.k; ctx.globalAlpha=PREF.under; ctx.imageSmoothingEnabled=s!==1; const x=(B.cx-V.cx)*V.k+W()/2-B.w/2*s, y=H()/2-(B.cy-V.cy)*V.k-B.h/2*s; ctx.drawImage(B.c,s===1?Math.round(x):x,s===1?Math.round(y):y,B.w*s,B.h*s); ctx.globalAlpha=1}
function gridStepOf(d){ if(PREF.grid&&PREF.gridStep*V.k>=9*d) return [PREF.gridStep,PREF.gridStep*10]; const t=26*d/V.k, e=Math.pow(10,Math.floor(Math.log10(t))), m=t/e<=1?1:t/e<=2?2:t/e<=5?5:10; return [m*e,m*e*(m===2?5:m===5?4:10)]}
function paintGrid(d){ if(PREF.gridv===false) return; const [a,b]=gridStepOf(d), x0=wx(0),x1=wx(W()),y0=wy(H()),y1=wy(0); ctx.strokeStyle=THM.grid; ctx.lineWidth=d; for(const [s,al] of [[a,.1],[b,.2]]){ if((x1-x0)/s>400) continue; ctx.globalAlpha=al; ctx.beginPath(); for(let x=Math.ceil(x0/s)*s;x<=x1;x+=s){ const p=Math.round(sx(x))+.5; ctx.moveTo(p,0); ctx.lineTo(p,H())} for(let y=Math.ceil(y0/s)*s;y<=y1;y+=s){ const p=Math.round(sy(y))+.5; ctx.moveTo(0,p); ctx.lineTo(W(),p)} ctx.stroke()} ctx.globalAlpha=1}

// ================================================================ the look of an item says what it is
const HATCH=new Map(); function hatch(c){ const d=DPR(), k=c+d; let p=HATCH.get(k); if(!p){ if(HATCH.size>60) HATCH.clear(); const n=Math.round(8*d), q=document.createElement('canvas'); q.width=q.height=n; const g=q.getContext('2d'); g.strokeStyle=c; g.lineWidth=1.1*d; g.beginPath(); for(const o of [-n,0,n]){ g.moveTo(o,n); g.lineTo(o+n,0)} g.stroke(); p=ctx.createPattern(q,'repeat'); HATCH.set(k,p)} return p}
function paintBody(it,c,d){ const oc=occOf(it), W1=PREF.disp==='wire', bad=(S.issues||{})[it.id];
  if(it.candidate){ const p=THM.pend; if(!W1){ ctx.fillStyle=p+'1f'; ctx.fill('evenodd')} ctx.setLineDash([6*d,4*d]); ctx.strokeStyle=p; ctx.lineWidth=1.6*d; ctx.stroke(); ctx.setLineDash([]); return}
  if(!it.include){ ctx.setLineDash([3*d,4*d]); ctx.strokeStyle=THM.off; ctx.lineWidth=d; ctx.stroke(); ctx.setLineDash([]); return}
  if(!W1){ if(oc==='porous'){ ctx.fillStyle=hatch(c); ctx.globalAlpha=.55; ctx.fill('evenodd'); ctx.globalAlpha=1} else if(oc!=='pass'){ ctx.fillStyle=c+(it.mode==='hole'?'2e':PREF.disp==='xray'?'22':it.lock?'2a':'52'); ctx.fill('evenodd')} }
  if(it.mode==='hole') ctx.setLineDash([6*d,3*d]); else if(oc==='pass') ctx.setLineDash([2*d,3*d]);
  if(bad){ ctx.strokeStyle='#e03131'; ctx.lineWidth=4*d; ctx.globalAlpha=.45; ctx.stroke(); ctx.globalAlpha=1}
  ctx.strokeStyle=c; ctx.lineWidth=(it.lock?1:1.5)*d; ctx.stroke(); ctx.setLineDash([]); if(it.lock) lockMark(it,c,d)}
function lockMark(it,c,d){ let x=0,y=0; for(const p of it.fp){ x+=p[0]; y+=p[1]} x=sx(x/it.fp.length); y=sy(y/it.fp.length)-16*d; ctx.beginPath(); ctx.arc(x,y-3*d,3*d,Math.PI,0); ctx.moveTo(x-3*d,y-3*d); ctx.lineTo(x-3*d,y); ctx.moveTo(x+3*d,y-3*d); ctx.lineTo(x+3*d,y); ctx.lineWidth=1.4*d; ctx.stroke(); ctx.fillStyle=c; ctx.fillRect(x-4.5*d,y,9*d,6.5*d); ctx.beginPath()}
function paintOrigin(d){ const x=sx(0),y=sy(0),L=30*d; for(const [c,ax,ay,t] of [['#e03131',1,0,'E'],['#2f9e44',0,-1,'N']]){ ctx.strokeStyle=ctx.fillStyle=c; ctx.lineWidth=2*d; ctx.beginPath(); ctx.moveTo(x,y); ctx.lineTo(x+ax*L,y+ay*L); ctx.stroke(); ctx.beginPath(); ctx.moveTo(x+ax*(L+7*d),y+ay*(L+7*d)); ctx.lineTo(x+ax*L+ay*4*d,y+ay*L+ax*4*d); ctx.lineTo(x+ax*L-ay*4*d,y+ay*L-ax*4*d); ctx.closePath(); ctx.fill(); ctx.fillText(t,x+ax*(L+10*d)+(ay?5*d:0),y+ay*(L+4*d)+(ax?4*d:0))} ctx.fillStyle=THM.cv; ctx.strokeStyle='#c92a2a'; ctx.lineWidth=1.6*d; ctx.beginPath(); ctx.arc(x,y,3.5*d,0,7); ctx.fill(); ctx.stroke()}

// ================================================================ one hover for the plan, 3D, elevation, tree and tables
let HOVI=null; function setHover(id,from){ if(HOVI===id) return; const old=HOVI; HOVI=id; const k=id!==null&&id!==undefined&&IDX[id]!==undefined?IDX[id]:-1; if(k!==HOVER3){ HOVER3=k; if(view!=='2d') kick()} if(from!=='2d') drawTop();
  for(const [i,on] of [[old,false],[id,true]]) if(i) for(const e of document.querySelectorAll(`#tb tr[data-id="${CSS.escape(i)}"],#sp_model [data-id="${CSS.escape(i)}"],#sp_prop [data-id="${CSS.escape(i)}"]`)) e.classList.toggle('hov',on)}
{ const f=toolHover; toolHover=function(w,c){ f(w,c); if(!IN3) setHover(HOV&&HOV.it?HOV.it.id:null,'2d')} }
cv.addEventListener('pointerleave',()=>{ if(HOV){ HOV=null; drawTop()} setHover(null,'2d')});
for(const h of ['bottom','left']) document.addEventListener('mouseover',e=>{ const p=e.target.closest&&e.target.closest('#'+h); if(!p) return; const r=e.target.closest('[data-id]'); setHover(r?r.dataset.id:null,'list')});
for(const h of ['bottom','left']) window.addEventListener('load',()=>$(h)&&$(h).addEventListener('mouseleave',()=>setHover(null,'list')));
// a finding / row that was jumped to pulses for a moment
let PING=null; function ping(x,y,z){ PING={x,y,z:z||0,t:performance.now()}; const go=()=>{ if(!PING) return; if(performance.now()-PING.t>2600) PING=null; else requestAnimationFrame(go); drawTop(); if(view!=='2d') kick()}; go()}
{ const f=paintTop; paintTop=function(d){ if(HOVI&&!(HOV&&HOV.it&&HOV.it.id===HOVI)&&!sel.has(HOVI)){ const it=S.items.find(i=>i.id===HOVI); if(it&&it.fp){ ctx.strokeStyle='#f59f00'; ctx.lineWidth=2.6*d; isRef(it)?paintRef(it,'#f59f00',2.6):(itemPath(it),ctx.stroke())} }
   f(d); if(PING){ const t=((performance.now()-PING.t)%650)/650; ctx.strokeStyle='#ff6b00'; ctx.lineWidth=3*d; for(const q of [t,(t+.5)%1]){ ctx.globalAlpha=1-q; ctx.beginPath(); ctx.arc(sx(PING.x),sy(PING.y),(8+34*q)*d,0,7); ctx.stroke()} ctx.globalAlpha=1} if(view==='elev'&&ELEV.cut) paintSecLine(d); selBar()} }

// ================================================================ frame rate (measured while something moves)
const FR={t:0,fps:0,ms:0,u:0}; function frameTick(ms){ const n=performance.now(), dt=n-FR.t; FR.t=n; FR.ms=FR.ms*.8+ms*.2; if(dt>1&&dt<150) FR.fps=FR.fps?FR.fps*.88+1000/dt*.12:1000/dt; if(n-FR.u>300){ FR.u=n; const e=$('sb_fps'); if(e) e.textContent=FR.fps?Math.min(240,Math.round(FR.fps))+' fps':'– fps'} }

// ================================================================ camera: perspective / orthographic, standard views, elevation
const ELEV={side:'S',cut:false,pos:0}; let CAM0=null, ELH=null, ELFIT=false;
const isOrtho=()=>view==='elev'||!!PREF.orthoc;
const SIDES={S:[-Math.PI/2,[0,-1],'South'],N:[Math.PI/2,[0,1],'North'],E:[0,[1,0],'East'],W:[Math.PI,[-1,0],'West']};
function secPlane(){ if(view!=='elev'||!ELEV.cut) return null; const [,n]=SIDES[ELEV.side]; return [n[0],n[1],n[0]*ELEV.pos+n[1]*ELEV.pos,1]}
function camTo(az,el){ while(az-CT.az>Math.PI) az-=2*Math.PI; while(az-CT.az<-Math.PI) az+=2*Math.PI; CT.az=az; CT.el=el; VEL.az=VEL.el=0; gl3dDraw()}
camPreset=function(p){ if(p==='fit') return view==='elev'?elevFit():loadMesh(true); const T=-Math.PI/2, v={iso:[-0.9,0.62],top:[T,1.565],bottom:[T,-1.565],front:[T,0],south:[T,0],side:[0,0],east:[0,0],north:[-T,0],west:[Math.PI,0]}[p]; camTo(...v)};
function setOrtho(on){ PREF.orthoc=on; savePref(); shellSync(); kick()}
function elevGo(side,fitIt){ ELEV.side=side; const [az]=SIDES[side]; CT.az=CAM.az=az; CT.el=CAM.el=0; VEL.az=VEL.el=0; if(BB3){ const k=side==='E'||side==='W'?0:1; ELEV.lo=BB3[0][k]; ELEV.hi=BB3[1][k]; if(!(ELEV.pos>=ELEV.lo&&ELEV.pos<=ELEV.hi)||ELEV.k!==k) ELEV.pos=(ELEV.lo+ELEV.hi)/2; ELEV.k=k} if(fitIt) elevFit(); elevBar(); v3text(); kick(); drawTop()}
function elevFit(){ if(!BB3) return void(ELFIT=true); const [a,b]=BB3, k=ELEV.side==='E'||ELEV.side==='W'?1:0, r=glc.getBoundingClientRect(), as=r.width/Math.max(r.height,1); CT.tx=(a[0]+b[0])/2; CT.ty=(a[1]+b[1])/2; CT.tz=(a[2]+b[2])/2; CT.dist=(Math.max((b[2]-a[2])/2*1.35,(b[k]-a[k])/2/as*1.12)+.5)/Math.tan(FOV/2); Object.assign(CAM,CT); kick()}
function elevHover(e){ const c=cursorRay(e,CAM), E=eye(); ELH=[0,1,2].map(i=>E[i]+(c.right[i]*c.ox+c.up[i]*c.oy)*CAM.dist); const n=ELEV.side==='E'||ELEV.side==='W'?'Y '+ELH[1].toFixed(3):'X '+ELH[0].toFixed(3); $('sb_xyz').textContent=`${n}  Z ${ELH[2].toFixed(3)} m`; kick()}
glc.addEventListener('mouseleave',()=>{ if(ELH){ ELH=null; kick()} });
function elevBar(){ const h=$('elbar'); if(!h) return; h.style.display=view==='elev'?'flex':'none'; if(view!=='elev') return; h.innerHTML=Object.keys(SIDES).map(k=>`<button data-el="${k}" class="${ELEV.side===k?'on':''}" title="look from the ${SIDES[k][2]}">${k}</button>`).join('')+`<label title="cut the model at a plane; drag the line in the plan or this slider"><input type="checkbox" id="el_cut" ${ELEV.cut?'checked':''}> Section</label>`+(ELEV.cut?`<input type="range" id="el_pos" min="${ELEV.lo}" max="${ELEV.hi}" step="0.05" value="${ELEV.pos}"><span class="kv">${ELEV.k?'Y':'X'} <b id="el_v">${ELEV.pos.toFixed(2)}</b></span>`:'')+'<button data-el="fit">Fit</button>'}
function secTo(v){ ELEV.pos=Math.max(ELEV.lo,Math.min(ELEV.hi,v)); const e=$('el_v'); if(e){ e.textContent=ELEV.pos.toFixed(2); $('el_pos').value=ELEV.pos} kick(); drawTop()}
function paintSecLine(d){ const [,n,t]=SIDES[ELEV.side], h=ELEV.k===1, p=ELEV.pos; ctx.strokeStyle=ctx.fillStyle='#f03e3e'; ctx.lineWidth=2*d; ctx.setLineDash([14*d,5*d,3*d,5*d]); ctx.beginPath(); if(h){ ctx.moveTo(0,sy(p)); ctx.lineTo(W(),sy(p))} else { ctx.moveTo(sx(p),0); ctx.lineTo(sx(p),H())} ctx.stroke(); ctx.setLineDash([]);
  for(const f of [.12,.88]){ const x=h?W()*f:sx(p), y=h?sy(p):H()*f, vx=-n[0],vy=n[1]; ctx.beginPath(); ctx.moveTo(x+vx*16*d,y+vy*16*d); ctx.lineTo(x+vy*7*d,y+vx*7*d); ctx.lineTo(x-vy*7*d,y-vx*7*d); ctx.closePath(); ctx.fill()} }
let SECD=false; cv.addEventListener('pointerdown',e=>{ if(view!=='elev'||!ELEV.cut||e.button!==0||!['select','pan'].includes(mode)) return; const w=ptXY(e); IN3=false; if(Math.abs((ELEV.k?w[1]:w[0])-ELEV.pos)>tolW(6)) return; e.stopImmediatePropagation(); SECD=true; cv.setPointerCapture(e.pointerId)},true);
cv.addEventListener('pointermove',e=>{ if(!SECD) return; e.stopImmediatePropagation(); const w=ptXY(e); secTo(ELEV.k?w[1]:w[0])},true);
for(const n of ['pointerup','pointercancel','click']) cv.addEventListener(n,e=>{ if(!SECD) return; e.stopImmediatePropagation(); if(n!=='pointerup') SECD=false; else setTimeout(()=>{SECD=false},0)},true);
{ const f=buildMesh; buildMesh=function(fitCam){ f(fitCam); if(view==='elev'&&BB3&&(ELFIT||fitCam)){ ELFIT=false; elevGo(ELEV.side,true)} else if(view==='elev') elevBar(); if(window.zsBounds) zsBounds()} }
{ const f=setView; setView=function(v){ const was=view; if(was==='elev'&&v!=='elev'&&CAM0){ Object.assign(CT,CAM0); Object.assign(CAM,CAM0); CAM0=null} if(v==='elev'&&was!=='elev'){ CAM0={...CT}; ELFIT=true} f(v); $('vte').classList.toggle('on',v==='elev'); $('v3').classList.toggle('elv',v==='elev'); PREF.view=v; savePref(); if(v==='elev'&&BB3){ ELFIT=false; elevGo(ELEV.side,true)} elevBar(); v3text(); if(window.shellSync) shellSync()} }
function v3text(){ $('v3t').textContent=view==='elev'?`${ELEV.cut?'Section':'Elevation'} seen from the ${SIDES[ELEV.side][2]} · ${V3INFO} · drag = pan · wheel = zoom`:`3D · ${V3INFO} · drag = orbit · middle / Space-drag = pan · wheel = zoom · double-click = fly to`}
// levels and a height scale over the elevation; pulse and work level in every 3D view
{ const f=paint3; paint3=function(){ f(); const o=$('ov3'); if(!o.width||!S||!S.open) return; const g=o.getContext('2d'), d=DPR(), M=camMat(), w=o.width/d, h=o.height/d; g.setTransform(d,0,0,d,0,0); g.font='600 11px Segoe UI';
   if(view==='elev'){ const y=z=>{ const s=proj3([CAM.tx,CAM.ty,z],M); return s?s[1]:-99}, wpp=2*CAM.dist*Math.tan(FOV/2)/h, t=34*wpp, e=Math.pow(10,Math.floor(Math.log10(t))), st=(t/e<=1?1:t/e<=2?2:t/e<=5?5:10)*e; const z1=CAM.tz+h/2*wpp, z0=CAM.tz-h/2*wpp; g.strokeStyle=THM.grid; g.fillStyle=THM.mute; g.lineWidth=1; for(let z=Math.ceil(z0/st)*st;z<=z1;z+=st){ const q=y(z); g.globalAlpha=.8; g.beginPath(); g.moveTo(0,q); g.lineTo(8,q); g.stroke(); g.fillText(z.toFixed(st<1?st<.1?2:1:0),11,q+4); g.globalAlpha=.13; g.beginPath(); g.moveTo(44,q); g.lineTo(w,q); g.stroke()} g.globalAlpha=1;
     for(const [z,t,c] of [[0,'Ground 0.00','#2f9e44'],...(S.levels||[]).filter(l=>l.z).map(l=>[l.z,`${l.name} ${(+l.z).toFixed(2)}`,THM.win])]){ const q=y(z); if(q<0||q>h) continue; g.strokeStyle=g.fillStyle=c; g.lineWidth=1.4; g.setLineDash([10,4]); g.beginPath(); g.moveTo(44,q); g.lineTo(w,q); g.stroke(); g.setLineDash([]); g.textAlign='right'; g.fillText(t,w-8,q-4); g.textAlign='left'}
     if(ELH&&!glDrag){ const s=proj3(ELH,M); if(s){ g.strokeStyle='#f59f00'; g.lineWidth=1; g.setLineDash([3,3]); g.beginPath(); g.moveTo(44,s[1]); g.lineTo(w,s[1]); g.moveTo(s[0],0); g.lineTo(s[0],h); g.stroke(); g.setLineDash([]); g.fillStyle='#f59f00'; g.fillText(`Z ${ELH[2].toFixed(2)}`,48,s[1]-4)} } }
   else { const z=planeZ(); if((drawing3()||Math.abs(z)>1e-6)&&BB3){ const [a,b]=BB3, f=[[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]].map(p=>proj3([p[0],p[1],z],M)); if(f.every(Boolean)){ g.beginPath(); f.forEach((p,i)=>i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1])); g.closePath(); g.fillStyle='rgba(14,165,233,.05)'; g.fill(); g.strokeStyle='rgba(14,165,233,.6)'; g.setLineDash([6,5]); g.lineWidth=1; g.stroke(); g.setLineDash([]); g.fillStyle=THM.win; g.fillText(`Work level Z ${z.toFixed(2)} m`,f[0][0]+6,f[0][1]-5)} } }
   if(PING){ const s=proj3([PING.x,PING.y,PING.z],M), t=((performance.now()-PING.t)%650)/650; if(s){ g.strokeStyle='#ff6b00'; g.lineWidth=3; g.globalAlpha=1-t; g.beginPath(); g.arc(s[0],s[1],8+34*t,0,7); g.stroke(); g.globalAlpha=1} }
   if(HOVI&&NOGL){ const it=S.items.find(i=>i.id===HOVI); if(it&&it.fp){ g.strokeStyle='#f59f00'; g.lineWidth=2; g.beginPath(); it.fp.forEach((p,i)=>{ const s=proj3([p[0],p[1],zr(it)[1]],M); if(s) i?g.lineTo(s[0],s[1]):g.moveTo(s[0],s[1])}); g.closePath(); g.stroke()} } if(view==='3d') selBar()} }

// ================================================================ view cube: faces, edges and corners turn the camera
const CUBE=[['TOP',[0,0,1],[1,0,0],[0,1,0]],['BOTTOM',[0,0,-1],[1,0,0],[0,-1,0]],['S',[0,-1,0],[1,0,0],[0,0,1]],['N',[0,1,0],[-1,0,0],[0,0,1]],['E',[1,0,0],[0,1,0],[0,0,1]],['W',[-1,0,0],[0,-1,0],[0,0,1]]]; let CUBEH=null;
const cubeP=v=>{ const ca=Math.cos(CAM.az),sa=Math.sin(CAM.az),ce=Math.cos(CAM.el),se=Math.sin(CAM.el); return [v[0]*-sa+v[1]*ca, -(v[0]*-ca*se+v[1]*-sa*se+v[2]*ce), v[0]*ca*ce+v[1]*sa*ce+v[2]*se]};
gizmo=function(){ const c=$('gz'); if(!c) return; const g=c.getContext('2d'), d=DPR(), s=25; if(c.width!==110*d){ c.width=110*d; c.height=110*d} g.setTransform(1,0,0,1,0,0); g.clearRect(0,0,c.width,c.height); if(view==='elev') return; const dk=THM.cv3[0]<.5;
  g.setTransform(d,0,0,d,0,0); g.font='700 10px Segoe UI'; g.textAlign='center'; g.textBaseline='middle'; for(const [t,x,y,q] of [['N',0,1,'#e03131'],['E',1,0,THM.mute],['S',0,-1,THM.mute],['W',-1,0,THM.mute]]){ const p=cubeP([x*1.72,y*1.72,-1]); g.fillStyle=q; g.globalAlpha=p[2]>-1.2?1:.45; g.fillText(t,55+p[0]*s,55+p[1]*s)} g.globalAlpha=1;
  for(const [t,n,u,v] of CUBE){ if(cubeP(n)[2]<=.02) continue; const P=(a,b)=>{ const q=cubeP([0,1,2].map(i=>n[i]+a*u[i]+b*v[i])); return [55+q[0]*s,55+q[1]*s]}; g.setTransform(d,0,0,d,0,0); g.beginPath(); [[-1,-1],[1,-1],[1,1],[-1,1]].forEach((q,i)=>{ const p=P(...q); i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1])}); g.closePath(); g.fillStyle=dk?'#2b3a4d':'#e9eef4'; g.fill(); g.strokeStyle=dk?'#5b748f':'#9fb0c3'; g.lineWidth=1.2; g.stroke();
    if(CUBEH&&CUBEH.t===t){ const z=([a])=>a===0?[-.55,.55]:a>0?[.55,1]:[-1,-.55], A=z([CUBEH.x]),B=z([CUBEH.y]); g.beginPath(); [[A[0],B[0]],[A[1],B[0]],[A[1],B[1]],[A[0],B[1]]].forEach((q,i)=>{ const p=P(...q); i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1])}); g.closePath(); g.fillStyle='rgba(14,165,233,.55)'; g.fill()}
    const o=P(0,0),a=P(1,0),b=P(0,1); g.setTransform(d*(a[0]-o[0])/s,d*(a[1]-o[1])/s,-d*(b[0]-o[0])/s,-d*(b[1]-o[1])/s,d*o[0],d*o[1]); g.fillStyle=dk?'#e3edf7':'#2b3a4a'; g.font=`700 ${t.length>3?9:t.length>1?13:18}px Segoe UI`; g.fillText(t,0,1)} };
function cubeAt(e){ const r=$('gz').getBoundingClientRect(), x=(e.clientX-r.left-55)/25, y=(e.clientY-r.top-55)/25; for(const [t,n,u,v] of CUBE){ if(cubeP(n)[2]<=.02) continue; const o=cubeP(n),a=cubeP(u),b=cubeP(v), D=a[0]*b[1]-a[1]*b[0]; if(Math.abs(D)<.02) continue; const qx=x-o[0],qy=y-o[1], p=(qx*b[1]-qy*b[0])/D, q=(a[0]*qy-a[1]*qx)/D; if(Math.abs(p)<=1&&Math.abs(q)<=1){ const z=k=>k>.55?1:k<-.55?-1:0; return {t,x:z(p),y:z(q),d:[0,1,2].map(i=>n[i]+z(p)*u[i]+z(q)*v[i])}} } return null}
$('gz').addEventListener('pointermove',e=>{ if(view==='elev') return; const h=cubeAt(e), k=JSON.stringify(h); if(k!==JSON.stringify(CUBEH)){ CUBEH=h; $('gz').style.cursor=h?'pointer':''; gizmo()} });
$('gz').addEventListener('pointerleave',()=>{ CUBEH=null; gizmo()});
$('gz').addEventListener('click',e=>{ const h=view!=='elev'&&cubeAt(e); if(!h) return; const v=h.d, L=Math.hypot(...v), el=Math.asin(v[2]/L); camTo(Math.abs(v[0])+Math.abs(v[1])<1e-6?-Math.PI/2:Math.atan2(v[1],v[0]),Math.max(-1.565,Math.min(1.565,el)))});
$('elbar').addEventListener('click',e=>{ const b=e.target.closest('[data-el]'); if(!b) return; if(b.dataset.el==='fit') elevFit(); else elevGo(b.dataset.el,true)});
$('elbar').addEventListener('input',e=>{ if(e.target.id==='el_cut'){ ELEV.cut=e.target.checked; elevGo(ELEV.side)} else if(e.target.id==='el_pos') secTo(+e.target.value)});

// ================================================================ Space: held with a drag = pan, tapped = the same as Enter
const SPACE={down:false,used:false};
document.addEventListener('keydown',e=>{ if(e.key!==' '||typing(e.target)||$('dlg').style.display==='flex'||$('pal').style.display==='flex') return; e.preventDefault(); e.stopImmediatePropagation(); if(!SPACE.down){ SPACE.down=true; SPACE.used=false; cv.style.cursor='grab'} },true);
document.addEventListener('keyup',e=>{ if(e.key!==' '||!SPACE.down) return; SPACE.down=false; cv.style.cursor=mode==='pan'?'grab':'crosshair'; if(!SPACE.used) document.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true,cancelable:true}))},true);
window.addEventListener('blur',()=>{ SPACE.down=false});
cv.addEventListener('pointerdown',e=>{ if(!SPACE.down||e.button!==0||!S||!S.open) return; e.stopImmediatePropagation(); SPACE.used=true; IN3=false; cv.setPointerCapture(e.pointerId); drag={x:e.clientX,y:e.clientY,w:ptXY(e),pan:true,cx:V.cx,cy:V.cy,button:1}; downAt=[-99,-99,ptXY(e)]; justDragged=true; cv.style.cursor='grabbing'},true);

// ================================================================ Z slice: work on one deck without the ones above it
function zsBounds(){ if(!S||!S.open) return; let a=0,b=0; for(const it of S.items){ if(isRef(it)) continue; const [p,q]=zr(it); a=Math.min(a,p); b=Math.max(b,q)} for(const l of S.levels||[]) b=Math.max(b,+l.z); a=Math.floor(a*2)/2; b=Math.ceil(b*2)/2; if(b-a<1) b=a+1; const full=ZS.hi>=ZS.b-1e-6&&ZS.lo<=ZS.a+1e-6; ZS.a=a; ZS.b=b; if(!ZS.on||full){ if(!ZS.on||ZS.lo<a) ZS.lo=a; if(!ZS.on||full) ZS.hi=b} ZS.lo=Math.max(a,Math.min(ZS.lo,b)); ZS.hi=Math.max(ZS.lo,Math.min(ZS.hi,b)); zsPaint()}
function zsPaint(){ const h=$('zsl'); if(!h) return; h.classList.toggle('on',ZS.on); $('zsb').classList.toggle('on',ZS.on); if(!ZS.on) return; const p=v=>(1-(v-ZS.a)/(ZS.b-ZS.a))*100; $('zs_hi').style.top=p(ZS.hi)+'%'; $('zs_lo').style.top=p(ZS.lo)+'%'; $('zs_band').style.top=p(ZS.hi)+'%'; $('zs_band').style.height=Math.max(0,p(ZS.lo)-p(ZS.hi))+'%'; $('zs_hi').firstChild.textContent=ZS.hi.toFixed(2); $('zs_lo').firstChild.textContent=ZS.lo.toFixed(2); $('zs_t').innerHTML=`<span>${ZS.b.toFixed(1)}</span><span>${ZS.a.toFixed(1)}</span>`;
  $('zs_lv').innerHTML=[0,...(S.levels||[]).map(l=>+l.z)].filter((v,i,l)=>l.indexOf(v)===i).map(z=>`<i style="top:${p(z)}%"></i>`).join('')}
function zsSet(lo,hi,quiet){ ZS.lo=Math.max(ZS.a,Math.min(lo,ZS.b)); ZS.hi=Math.max(ZS.lo,Math.min(hi,ZS.b)); zsPaint(); draw(); if(view!=='2d') kick(); clearTimeout(zsSet.t); zsSet.t=setTimeout(()=>{ if(window.treeRender) treeRender(); if(window.statusBar) statusBar()},quiet?120:0)}
function zsToggle(on){ ZS.on=on===undefined?!ZS.on:on; zsBounds(); draw(); if(view!=='2d') kick(); if(window.treeRender) treeRender(); statusBar()}
function zsDecks(e){ const L=[...new Set([ZS.a,0,...(S.levels||[]).map(l=>+l.z)])].sort((a,b)=>a-b), nm=z=>{ const l=(S.levels||[]).find(l=>Math.abs(l.z-z)<1e-6); return l?l.name:z===0?'Ground':'Bottom'}; menuAt(e,[['Show only'],...L.map((z,i)=>[`${nm(z)}  ${z.toFixed(2)} → ${(i+1<L.length?L[i+1]:ZS.b).toFixed(2)} m`,()=>{ ZS.on=true; zsBounds(); zsSet(z,i+1<L.length?L[i+1]:ZS.b)}]),'-',['Below the work level + 3 m',()=>{ ZS.on=true; zsBounds(); zsSet(ZS.a,planeZ()+3)}],['Everything',()=>zsToggle(false)],['New work level…',addLevel]])}
{ const h=$('zsl'), T=$('zs_tr'); let g=null; const val=e=>{ const r=T.getBoundingClientRect(); return ZS.b-(e.clientY-r.top)/r.height*(ZS.b-ZS.a)}, rd=(v,e)=>{ if(e.shiftKey) return +v.toFixed(2); const near=[0,...(S.levels||[]).map(l=>+l.z)].find(z=>Math.abs(z-v)<(ZS.b-ZS.a)*.025); return near!==undefined?near:Math.round(v*20)/20};
  T.addEventListener('pointerdown',e=>{ e.preventDefault(); T.setPointerCapture(e.pointerId); const v=val(e), k=e.target.closest('#zs_hi')?'hi':e.target.closest('#zs_lo')?'lo':e.target.id==='zs_band'?'band':Math.abs(v-ZS.hi)<Math.abs(v-ZS.lo)?'hi':'lo'; g={k,v,lo:ZS.lo,hi:ZS.hi}; if(k!=='band') mv(e)});
  const mv=e=>{ if(!g) return; const v=val(e); if(g.k==='hi') zsSet(ZS.lo,Math.max(rd(v,e),ZS.lo+.05),true); else if(g.k==='lo') zsSet(Math.min(rd(v,e),ZS.hi-.05),ZS.hi,true); else { const w=g.hi-g.lo, lo=Math.max(ZS.a,Math.min(rd(g.lo+v-g.v,e),ZS.b-w)); zsSet(lo,lo+w,true)} };
  T.addEventListener('pointermove',mv); for(const n of ['pointerup','pointercancel']) T.addEventListener(n,()=>{g=null}); $('zsb').onclick=()=>zsToggle(); $('zs_d').onclick=zsDecks}
"""
