# JavaScript of the 3D view: plain WebGL 1 (no libraries, works offline).
# Smooth damped orbit / pan / zoom (to the cursor), double-click to fly to an item, hover names, edge outlines,
# selection highlight for every selected item, axis gizmo, off-screen picking. Mesh comes from /api/mesh (same
# faces as the 3D DXF export).
JS_3D = r"""
let GL=null,P3=null,LOC=null,BUF=null,EDG=null,ID_OF=[],IDX={},gridBuf=null,FB=null,meshT=null,glDrag=null,RAF=0,HOVER3=-1,hoverT=null,BBOX3=null;
const CAM={tx:0,ty:0,tz:0,dist:50,az:-0.9,el:0.75}, CT={tx:0,ty:0,tz:0,dist:50,az:-0.9,el:0.75}, VEL={az:0,el:0};
const FOV=0.8;
const glc=$('gl');
function hex2rgb(h){h=(h||'#888888').replace('#','');if(h.length===3)h=h.split('').map(c=>c+c).join('');const n=parseInt(h,16);return [(n>>16&255)/255,(n>>8&255)/255,(n&255)/255]}
function m4mul(a,b){const o=new Float32Array(16);for(let i=0;i<4;i++)for(let j=0;j<4;j++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+j]*b[i*4+k];o[i*4+j]=s}return o}
function m4persp(fov,asp,n,f){const t=1/Math.tan(fov/2),o=new Float32Array(16);o[0]=t/asp;o[5]=t;o[10]=(f+n)/(n-f);o[11]=-1;o[14]=2*f*n/(n-f);return o}
function m4look(e,c,u){const z=norm([e[0]-c[0],e[1]-c[1],e[2]-c[2]]),x=norm(cross(u,z)),y=cross(z,x);const o=new Float32Array(16);
  o[0]=x[0];o[4]=x[1];o[8]=x[2];o[1]=y[0];o[5]=y[1];o[9]=y[2];o[2]=z[0];o[6]=z[1];o[10]=z[2];o[12]=-dot(x,e);o[13]=-dot(y,e);o[14]=-dot(z,e);o[15]=1;return o}
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],norm=a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l]};
const VS=`attribute vec3 aP;attribute vec3 aN;attribute vec3 aC;attribute float aI;attribute float aS;
uniform mat4 uM;uniform float uPick;uniform float uHover;uniform float uLine;uniform vec3 uEye;varying vec3 vC;varying float vF;
void main(){gl_Position=uM*vec4(aP,1.0); vF=0.0;
 if(uPick>0.5){float i=aI+1.0;vC=vec3(mod(i,256.0),mod(floor(i/256.0),256.0),floor(i/65536.0))/255.0;return;}
 if(uLine>0.5){vC=aC;if(aS>0.5)vC=vec3(0.02,0.52,0.78);if(uLine>1.5)gl_Position.z-=0.00012*gl_Position.w;return;}
 vec3 n=normalize(aN); vec3 v=normalize(uEye-aP); if(dot(n,v)<0.0) n=-n;
 vec3 L1=normalize(vec3(0.45,0.35,0.85)); vec3 L2=normalize(vec3(-0.6,-0.5,0.3));
 float dif=max(dot(n,L1),0.0)*0.62+max(dot(n,L2),0.0)*0.18; float sky=0.5+0.5*n.z;
 vec3 c=aC*(0.30+0.16*sky+dif); vec3 h=normalize(L1+v); c+=vec3(0.10)*pow(max(dot(n,h),0.0),24.0);
 if(aS>0.5) c=mix(c,vec3(0.05,0.55,0.95),0.55);
 if(abs(aI-uHover)<0.5) c=mix(c,vec3(1.0,0.62,0.15),0.35);
 vC=c;}`;
const FS=`precision mediump float;varying vec3 vC;varying float vF;void main(){gl_FragColor=vec4(vC,1.0);}`;
function glInit(){ if(GL) return true; GL=glc.getContext('webgl',{antialias:true,preserveDrawingBuffer:false}); if(!GL){toast('WebGL is not available in this browser',true);return false}
  const sh=(t,s)=>{const o=GL.createShader(t);GL.shaderSource(o,s);GL.compileShader(o);if(!GL.getShaderParameter(o,GL.COMPILE_STATUS))throw GL.getShaderInfoLog(o);return o};
  P3=GL.createProgram();GL.attachShader(P3,sh(GL.VERTEX_SHADER,VS));GL.attachShader(P3,sh(GL.FRAGMENT_SHADER,FS));GL.linkProgram(P3); GL.useProgram(P3);
  LOC={}; for(const n of ['aP','aN','aC','aI','aS']) LOC[n]=GL.getAttribLocation(P3,n); for(const n of ['uM','uPick','uHover','uLine','uEye']) LOC[n]=GL.getUniformLocation(P3,n);
  GL.enable(GL.DEPTH_TEST); GL.enable(GL.POLYGON_OFFSET_FILL); GL.polygonOffset(1,1); return true}
function gl3dResize(){ const r=$('v3').getBoundingClientRect(); if(!r.width) return; const w=Math.round(r.width*DPR()),h=Math.round(r.height*DPR()); if(glc.width!==w||glc.height!==h){glc.width=w;glc.height=h;FB=null} if(view!=='2d') gl3dDraw()}
window.gl3dResize=gl3dResize;
async function gl3dShow(){ if(!glInit()) return; gl3dResize(); await flushSave(); await loadMesh(!BUF)}
function mesh3dLater(){ clearTimeout(meshT); meshT=setTimeout(async()=>{ try{ await flushSave(); await loadMesh(false)}catch(e){} },300)}
function mkBuf(a){const b=GL.createBuffer();GL.bindBuffer(GL.ARRAY_BUFFER,b);GL.bufferData(GL.ARRAY_BUFFER,a instanceof Float32Array?a:new Float32Array(a),GL.STATIC_DRAW);return b}
async function loadMesh(fitCam){ if(!S||!S.open||!glInit()) return; const j=await api('/api/mesh'); ID_OF=[]; IDX={};
  let nt=0; for(const m of j.items) nt+=m.tri.length/9;
  const P=new Float32Array(nt*9),N=new Float32Array(nt*9),C=new Float32Array(nt*9),I=new Float32Array(nt*3); let o=0;
  let lo=[1e18,1e18,1e18],hi=[-1e18,-1e18,-1e18]; const E=[],EC=[],EI=[], doEdges=nt<400000;
  j.items.forEach((m,k)=>{ ID_OF.push(m.id); IDX[m.id]=k; const it=S.items.find(i=>i.id===m.id); const col=hex2rgb(it?colOf(it):(CLS_COL[m.cls]||'#888')); const t=m.tri;
    const ilo=[1e18,1e18,1e18],ihi=[-1e18,-1e18,-1e18]; const em=doEdges?new Map():null;
    for(let q=0;q<t.length;q+=9){ const ax=t[q],ay=t[q+1],az=t[q+2],bx=t[q+3],by=t[q+4],bz=t[q+5],cx=t[q+6],cy=t[q+7],cz=t[q+8];
      const n=norm(cross([bx-ax,by-ay,bz-az],[cx-ax,cy-ay,cz-az]));
      for(let v=0;v<3;v++){ const x=t[q+v*3],y=t[q+v*3+1],z=t[q+v*3+2]; P[o*3]=x;P[o*3+1]=y;P[o*3+2]=z; N[o*3]=n[0];N[o*3+1]=n[1];N[o*3+2]=n[2]; C[o*3]=col[0];C[o*3+1]=col[1];C[o*3+2]=col[2]; I[o]=k; o++;
        if(x<ilo[0])ilo[0]=x;if(y<ilo[1])ilo[1]=y;if(z<ilo[2])ilo[2]=z;if(x>ihi[0])ihi[0]=x;if(y>ihi[1])ihi[1]=y;if(z>ihi[2])ihi[2]=z }
      if(em){ const V=[[ax,ay,az],[bx,by,bz],[cx,cy,cz]]; for(let e=0;e<3;e++){ const a=V[e],b=V[(e+1)%3]; const ka=a.map(v=>Math.round(v*1000)).join(','),kb=b.map(v=>Math.round(v*1000)).join(',');
        const key=ka<kb?ka+'|'+kb:kb+'|'+ka; const r=em.get(key); if(r) r.n.push(n); else em.set(key,{a,b,n:[n]}) } } }
    if(em){ const lum=0.3*col[0]+0.59*col[1]+0.11*col[2]; const dk=lum<0.33?col.map(c=>Math.min(1,c*0.6+0.32)):col.map(c=>c*0.45); for(const r of em.values()){ let edge=r.n.length===1; if(!edge){ const d=Math.abs(dot(r.n[0],r.n[1])); edge=d<0.86 }
        if(edge){ E.push(...r.a,...r.b); EC.push(...dk,...dk); EI.push(k,k)} } }
    m.lo=ilo; m.hi=ihi; for(let e=0;e<3;e++){lo[e]=Math.min(lo[e],ilo[e]);hi[e]=Math.max(hi[e],ihi[e])} });
  BBOX3=j.items.map(m=>[m.lo,m.hi]);
  const SB=new Float32Array(nt*3);
  BUF={p:mkBuf(P),n:mkBuf(N),c:mkBuf(C),i:mkBuf(I),s:mkBuf(SB),ids:I,count:nt*3};
  EDG=E.length?{p:mkBuf(E),n:mkBuf(new Float32Array(E.length)),c:mkBuf(EC),i:mkBuf(EI),s:mkBuf(new Float32Array(EI.length)),ids:new Float32Array(EI),count:E.length/3}:null;
  if(!nt&&geoBB){lo=[geoBB[0],geoBB[1],0];hi=[geoBB[2],geoBB[3],1]}
  if(G&&G.window){const xs=G.window.map(p=>p[0]),ys=G.window.map(p=>p[1]);lo[0]=Math.min(lo[0],...xs);lo[1]=Math.min(lo[1],...ys);hi[0]=Math.max(hi[0],...xs);hi[1]=Math.max(hi[1],...ys);lo[2]=Math.min(lo[2],0);hi[2]=Math.max(hi[2],0)}
  // ground grid over the extents (1 / 5 / 10 m), axes in red (X / East) and green (Y / North)
  const span=Math.max(hi[0]-lo[0],hi[1]-lo[1]); const step=span>240?20:span>120?10:span>40?5:1, g=[],gc=[],gi=[];
  const x0=Math.floor(lo[0]/step)*step-step,x1=Math.ceil(hi[0]/step)*step+step,y0=Math.floor(lo[1]/step)*step-step,y1=Math.ceil(hi[1]/step)*step+step;
  const gcol=THM.cv3[0]<0.5?[0.20,0.25,0.31]:[0.80,0.83,0.87];
  for(let x=x0;x<=x1+1e-9;x+=step){g.push(x,y0,0,x,y1,0)} for(let y=y0;y<=y1+1e-9;y+=step){g.push(x0,y,0,x1,y,0)}
  const al=Math.max(3,step*2); g.push(0,0,0.002,al,0,0.002, 0,0,0.002,0,al,0.002);
  for(let k=0;k<g.length/3;k++){const ax=k>=g.length/3-4;gc.push(...(ax?(k<g.length/3-2?[0.86,0.15,0.15]:[0.15,0.62,0.2]):gcol));gi.push(-5)}
  gridBuf={p:mkBuf(g),n:mkBuf(new Float32Array(g.length)),c:mkBuf(gc),i:mkBuf(gi),s:mkBuf(new Float32Array(gi.length)),count:g.length/3};
  if(fitCam&&isFinite(lo[0])) camFit(lo,hi,true);
  sel3d(); $('v3t').textContent=`3D · ${j.items.length} solids · ${nt|0} triangles · drag = orbit · right-drag = pan · wheel = zoom · double-click = fly to`; gl3dDraw()}
function camFit(lo,hi,now){ const c=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2]; const r=Math.max(Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])/2,1);
  CT.tx=c[0];CT.ty=c[1];CT.tz=c[2];CT.dist=r/Math.sin(FOV/2)*1.05; if(now) Object.assign(CAM,CT); kick()}
function sel3d(){ if(!BUF) return; const on=new Set([...sel].map(id=>IDX[id]).filter(k=>k!==undefined));
  const f=(b)=>{ if(!b) return; const a=new Float32Array(b.count); for(let v=0;v<b.count;v++) a[v]=on.has(b.ids[v])?1:0; GL.bindBuffer(GL.ARRAY_BUFFER,b.s); GL.bufferData(GL.ARRAY_BUFFER,a,GL.STATIC_DRAW)};
  f(BUF); f(EDG)}
function eye(){ return [CAM.tx+CAM.dist*Math.cos(CAM.el)*Math.cos(CAM.az),CAM.ty+CAM.dist*Math.cos(CAM.el)*Math.sin(CAM.az),CAM.tz+CAM.dist*Math.sin(CAM.el)]}
function camMat(){ const e=eye(); const up=Math.abs(CAM.el)>1.55?[-Math.cos(CAM.az),-Math.sin(CAM.az),0]:[0,0,1];
  return m4mul(m4persp(FOV,glc.width/Math.max(glc.height,1),Math.max(CAM.dist/2000,0.005),CAM.dist*40+500),m4look(e,[CAM.tx,CAM.ty,CAM.tz],up))}
function bindDraw(b,prim){ for(const [n,buf,sz] of [['aP',b.p,3],['aN',b.n,3],['aC',b.c,3],['aI',b.i,1],['aS',b.s,1]]){const l=LOC[n]; if(l<0) continue; GL.bindBuffer(GL.ARRAY_BUFFER,buf);GL.enableVertexAttribArray(l);GL.vertexAttribPointer(l,sz,GL.FLOAT,false,0,0)}
  GL.drawArrays(prim,0,b.count)}
// render on demand; the camera eases to its target (damping) and keeps a little spin after a flick
function kick(){ if(!RAF) RAF=requestAnimationFrame(tick)}
function tick(){ RAF=0; if(view==='2d'||!GL) return; let moving=false;
  if(!glDrag&&(Math.abs(VEL.az)>1e-4||Math.abs(VEL.el)>1e-4)){ CT.az+=VEL.az; CT.el=Math.max(-0.2,Math.min(1.565,CT.el+VEL.el)); VEL.az*=0.88; VEL.el*=0.88; moving=true}
  for(const k of ['tx','ty','tz','az','el']){ const d=CT[k]-CAM[k]; if(Math.abs(d)>1e-5*(k==='az'||k==='el'?1:Math.max(CAM.dist,1))){ CAM[k]+=d*0.32; moving=true} else CAM[k]=CT[k] }
  const r=CT.dist/CAM.dist; if(Math.abs(r-1)>1e-4){ CAM.dist*=Math.pow(r,0.32); moving=true} else CAM.dist=CT.dist;
  render3(false); if(moving) kick()}
function gl3dDraw(){ if(!GL||!BUF) return; kick()}
function render3(pick){ GL.viewport(0,0,glc.width,glc.height); GL.useProgram(P3);
  GL.uniformMatrix4fv(LOC.uM,false,camMat()); GL.uniform3fv(LOC.uEye,eye()); GL.uniform1f(LOC.uPick,pick?1:0); GL.uniform1f(LOC.uHover,pick?-9:HOVER3); GL.uniform1f(LOC.uLine,0);
  if(pick) GL.clearColor(0,0,0,1); else{ const c=THM.cv3; GL.clearColor(c[0],c[1],c[2],1)}
  GL.clear(GL.COLOR_BUFFER_BIT|GL.DEPTH_BUFFER_BIT);
  if(!pick&&gridBuf){ GL.uniform1f(LOC.uLine,1); bindDraw(gridBuf,GL.LINES); GL.uniform1f(LOC.uLine,0)}
  if(BUF) bindDraw(BUF,GL.TRIANGLES);
  if(!pick&&EDG&&$('edges3')&&$('edges3').checked){ GL.uniform1f(LOC.uLine,2); bindDraw(EDG,GL.LINES); GL.uniform1f(LOC.uLine,0)}
  if(!pick) gizmo()}
function gizmo(){ const c=$('gz'); if(!c) return; const g=c.getContext('2d'), d=DPR(); if(c.width!==110*d){c.width=110*d;c.height=110*d}
  g.setTransform(d,0,0,d,0,0); g.clearRect(0,0,110,110); const ca=Math.cos(CAM.az),sa=Math.sin(CAM.az),ce=Math.cos(CAM.el),se=Math.sin(CAM.el);
  // camera basis: right = (-sin az, cos az, 0); up = (-cos az sin el, -sin az sin el, cos el)
  const P=v=>[55+36*(v[0]*-sa+v[1]*ca), 55-36*(v[0]*-ca*se+v[1]*-sa*se+v[2]*ce), v[0]*ca*ce+v[1]*sa*ce+v[2]*se];
  const ax=[[[1,0,0],'#e03131','E'],[[0,1,0],'#2f9e44','N'],[[0,0,1],'#1c7ed6','Z']].map(([v,c,t])=>[P(v),c,t]).sort((a,b)=>a[0][2]-b[0][2]);
  g.fillStyle=THM.cv3[0]<0.5?'rgba(20,26,34,.55)':'rgba(255,255,255,.6)'; g.beginPath(); g.arc(55,55,50,0,7); g.fill();
  for(const [p,c,t] of ax){ g.strokeStyle=c; g.lineWidth=2.4; g.beginPath(); g.moveTo(55,55); g.lineTo(p[0],p[1]); g.stroke(); g.fillStyle=c; g.beginPath(); g.arc(p[0],p[1],8,0,7); g.fill(); g.fillStyle='#fff'; g.font='bold 9px Segoe UI'; g.textAlign='center'; g.textBaseline='middle'; g.fillText(t,p[0],p[1]+0.5)} }
function fbo(){ if(FB&&FB.w===glc.width&&FB.h===glc.height) return FB; const f=GL.createFramebuffer(),t=GL.createTexture(),rb=GL.createRenderbuffer();
  GL.bindTexture(GL.TEXTURE_2D,t); GL.texImage2D(GL.TEXTURE_2D,0,GL.RGBA,glc.width,glc.height,0,GL.RGBA,GL.UNSIGNED_BYTE,null); GL.texParameteri(GL.TEXTURE_2D,GL.TEXTURE_MIN_FILTER,GL.NEAREST);
  GL.bindRenderbuffer(GL.RENDERBUFFER,rb); GL.renderbufferStorage(GL.RENDERBUFFER,GL.DEPTH_COMPONENT16,glc.width,glc.height);
  GL.bindFramebuffer(GL.FRAMEBUFFER,f); GL.framebufferTexture2D(GL.FRAMEBUFFER,GL.COLOR_ATTACHMENT0,GL.TEXTURE_2D,t,0); GL.framebufferRenderbuffer(GL.FRAMEBUFFER,GL.DEPTH_ATTACHMENT,GL.RENDERBUFFER,rb);
  GL.bindFramebuffer(GL.FRAMEBUFFER,null); FB={f,w:glc.width,h:glc.height}; return FB}
function gl3dPick(px,py){ if(!GL||!BUF) return null; const f=fbo(); GL.bindFramebuffer(GL.FRAMEBUFFER,f.f); render3(true); const d=new Uint8Array(4);
  GL.readPixels(Math.round(px),Math.round(glc.height-py),1,1,GL.RGBA,GL.UNSIGNED_BYTE,d); GL.bindFramebuffer(GL.FRAMEBUFFER,null); kick();
  const id=d[0]+d[1]*256+d[2]*65536-1; return id>=0&&id<ID_OF.length?id:null}
function focus3d(its){ if(!BBOX3) return; let lo=[1e18,1e18,1e18],hi=[-1e18,-1e18,-1e18],n=0; for(const it of its){ const k=IDX[it.id]; if(k===undefined) continue; n++; const [a,b]=BBOX3[k]; for(let e=0;e<3;e++){lo[e]=Math.min(lo[e],a[e]);hi[e]=Math.max(hi[e],b[e])}}
  if(!n) return; const c=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2]; const r=Math.max(Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])/2,0.5);
  CT.tx=c[0];CT.ty=c[1];CT.tz=c[2];CT.dist=Math.max(r/Math.sin(FOV/2)*1.3,1.5); kick()}
window.focus3d=focus3d;
// the point on the plane through the target (facing the camera) under the cursor
function cursorRay(e){ const r=glc.getBoundingClientRect(); const nx=((e.clientX-r.left)/r.width)*2-1, ny=1-((e.clientY-r.top)/r.height)*2;
  const ca=Math.cos(CT.az),sa=Math.sin(CT.az),ce=Math.cos(CT.el),se=Math.sin(CT.el); const fwd=[-ca*ce,-sa*ce,-se], right=[-sa,ca,0], up=[-ca*se,-sa*se,ce];
  const th=Math.tan(FOV/2), asp=r.width/Math.max(r.height,1); return {fwd,right,up,ox:nx*th*asp,oy:ny*th}}
glc.addEventListener('contextmenu',e=>e.preventDefault());
glc.addEventListener('mousedown',e=>{ glDrag={x:e.clientX,y:e.clientY,x0:e.clientX,y0:e.clientY,b:e.button,pan:e.button!==0||e.shiftKey,moved:false,t:performance.now()}; VEL.az=VEL.el=0; glc.style.cursor=glDrag.pan?'move':'grabbing'; $('tip3').style.display='none'});
window.addEventListener('mouseup',e=>{ if(!glDrag) return; const d=glDrag; glDrag=null; glc.style.cursor='grab'; if(view==='2d') return;
  if(d.moved){ if(!d.pan&&performance.now()-d.t>60){ /* keep the flick */ } else {VEL.az=VEL.el=0} return}
  if(e.target!==glc) return; const r=glc.getBoundingClientRect(); const k=gl3dPick((e.clientX-r.left)*DPR(),(e.clientY-r.top)*DPR()); const id=k===null?null:ID_OF[k];
  if(!e.shiftKey&&!e.ctrlKey) sel.clear(); if(id){ sel.has(id)&&(e.shiftKey||e.ctrlKey)?sel.delete(id):sel.add(id); const it=S.items.find(i=>i.id===id); if(it) showRow(it)}
  renderTable(); draw(); sel3d(); kick()});
glc.addEventListener('mousemove',e=>{ if(!glDrag){ clearTimeout(hoverT); hoverT=setTimeout(()=>hover3(e),45); return}
  const dx=e.clientX-glDrag.x,dy=e.clientY-glDrag.y; if(Math.abs(e.clientX-glDrag.x0)+Math.abs(e.clientY-glDrag.y0)>3) glDrag.moved=true; glDrag.x=e.clientX; glDrag.y=e.clientY; if(!glDrag.moved) return;
  if(glDrag.pan){ const r=glc.getBoundingClientRect(); const wpp=2*CT.dist*Math.tan(FOV/2)/Math.max(r.height,1); const c=cursorRay(e);
    for(let i=0;i<3;i++){ const m=(-dx*c.right[i]+dy*c.up[i])*wpp; const k=['tx','ty','tz'][i]; CT[k]+=m; CAM[k]+=m } render3(false) }
  else { const da=-dx*0.0075, de=dy*0.0075; CT.az+=da; CT.el=Math.max(-0.2,Math.min(1.565,CT.el+de)); VEL.az=da*0.6; VEL.el=de*0.6; kick()} });
glc.addEventListener('mouseleave',()=>{ clearTimeout(hoverT); if(HOVER3!==-1){HOVER3=-1;kick()} $('tip3').style.display='none'});
function hover3(e){ if(view==='2d'||!BUF||glDrag) return; const r=glc.getBoundingClientRect(); const k=gl3dPick((e.clientX-r.left)*DPR(),(e.clientY-r.top)*DPR()); const t=$('tip3');
  if(k===null){ if(HOVER3!==-1){HOVER3=-1;kick()} t.style.display='none'; glc.style.cursor='grab'; return}
  if(k!==HOVER3){HOVER3=k;kick()} const it=S.items.find(i=>i.id===ID_OF[k]); if(!it){t.style.display='none';return} const [a,b]=zr(it);
  t.innerHTML=`<b>${esc(it.name||it.id)}</b> · ${esc(it.cls)} · Z ${a.toFixed(2)}–${b.toFixed(2)} m`; t.style.display='block';
  const vr=$('v3').getBoundingClientRect(); t.style.left=Math.min(e.clientX-vr.left+14,vr.width-t.offsetWidth-6)+'px'; t.style.top=(e.clientY-vr.top+16)+'px'; glc.style.cursor='pointer'}
glc.addEventListener('dblclick',e=>{ const r=glc.getBoundingClientRect(); const k=gl3dPick((e.clientX-r.left)*DPR(),(e.clientY-r.top)*DPR());
  if(k===null) return loadMesh(true); const id=ID_OF[k]; const it=S.items.find(i=>i.id===id); if(it) focus3d([it])});
glc.addEventListener('wheel',e=>{ e.preventDefault(); const f=Math.pow(1.0018,e.deltaY*(e.deltaMode===1?33:1)); const nd=Math.max(0.3,Math.min(CT.dist*f,1e5));
  // zoom towards the point under the cursor: move the target along the cursor ray by the change of distance
  // the point under the cursor on the level of the orbit centre stays under the cursor; the centre keeps its height
  const c=cursorRay(e), D=[0,1,2].map(i=>c.fwd[i]+c.right[i]*c.ox+c.up[i]*c.oy);
  const E=[CT.tx+CT.dist*Math.cos(CT.el)*Math.cos(CT.az),CT.ty+CT.dist*Math.cos(CT.el)*Math.sin(CT.az),CT.tz+CT.dist*Math.sin(CT.el)];
  let t=D[2]<-0.05?(CT.tz-E[2])/D[2]:CT.dist; if(!(t>0)||t>CT.dist*6) t=CT.dist; const P=[E[0]+D[0]*t,E[1]+D[1]*t,E[2]+D[2]*t], f2=nd/CT.dist;
  CT.tx=P[0]+(CT.tx-P[0])*f2; CT.ty=P[1]+(CT.ty-P[1])*f2; CT.tz=P[2]+(CT.tz-P[2])*f2; CT.dist=nd; kick()},{passive:false});
function gl3dDrawIfOpen(){ if(view!=='2d') gl3dDraw() }
resize(); init();
"""
