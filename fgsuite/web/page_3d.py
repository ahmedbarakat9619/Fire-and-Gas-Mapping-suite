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
function m4ortho(r,t,n,f){const o=new Float32Array(16);o[0]=1/r;o[5]=1/t;o[10]=-2/(f-n);o[14]=-(f+n)/(f-n);o[15]=1;return o}
function m4look(e,c,u){const z=norm([e[0]-c[0],e[1]-c[1],e[2]-c[2]]),x=norm(cross(u,z)),y=cross(z,x);const o=new Float32Array(16);
  o[0]=x[0];o[4]=x[1];o[8]=x[2];o[1]=y[0];o[5]=y[1];o[9]=y[2];o[2]=z[0];o[6]=z[1];o[10]=z[2];o[12]=-dot(x,e);o[13]=-dot(y,e);o[14]=-dot(z,e);o[15]=1;return o}
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],norm=a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l]};
const VS=`attribute vec3 aP;attribute vec3 aN;attribute vec3 aC;attribute float aI;attribute float aS;
uniform mat4 uM;uniform float uPick;uniform float uHover;uniform float uLine;uniform vec3 uEye;varying vec3 vC;varying float vF;varying vec3 vP;
void main(){gl_Position=uM*vec4(aP,1.0); vF=0.0; vP=aP;
 if(uPick>0.5){float i=aI+1.0;vC=vec3(mod(i,256.0),mod(floor(i/256.0),256.0),floor(i/65536.0))/255.0;return;}
 if(uLine>0.5){vC=aC;if(aS>0.5)vC=vec3(0.02,0.52,0.78);if(uLine>1.5)gl_Position.z-=0.00006*gl_Position.w;return;}
 vec3 n=normalize(aN); vec3 v=normalize(uEye-aP); if(dot(n,v)<0.0) n=-n;
 vec3 L1=normalize(vec3(0.45,0.35,0.85)); vec3 L2=normalize(vec3(-0.6,-0.5,0.3));
 float dif=max(dot(n,L1),0.0)*0.62+max(dot(n,L2),0.0)*0.18; float sky=0.5+0.5*n.z;
 vec3 c=aC*(0.30+0.16*sky+dif); vec3 h=normalize(L1+v); c+=vec3(0.10)*pow(max(dot(n,h),0.0),24.0);
 if(aS>0.5) c=mix(c,vec3(0.05,0.55,0.95),0.55);
 if(abs(aI-uHover)<0.5) c=mix(c,vec3(1.0,0.62,0.15),0.35);
 vF=1.0; vC=c;}`;
// uClip: Z slice (from, to, on). uSec: section plane, everything with x*a + y*b > c is cut away. Cut solids show a hatch
const FS=`#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec3 vC;varying float vF;varying vec3 vP;uniform float uA;uniform vec4 uClip;uniform vec4 uSec;uniform float uHat;
void main(){ if(uClip.z>0.5&&(vP.z<uClip.x||vP.z>uClip.y)) discard; if(uSec.w>0.5&&vP.x*uSec.x+vP.y*uSec.y>uSec.z) discard;
 vec3 c=vC; if(vF>0.5&&uHat>0.5&&!gl_FrontFacing){ float s=mod(gl_FragCoord.x+gl_FragCoord.y,9.0); c=s<2.0?mix(vC,vec3(uHat>1.5?0.08:0.95),0.7):mix(vC,vec3(1.0),0.22);}
 gl_FragColor=vec4(c,uA);}`;
let NOGL=false, EW=null;   // no WebGL (old graphics driver / remote desktop): the model is drawn as wire lines on the overlay
glc.addEventListener('webglcontextlost',e=>{ e.preventDefault(); GL=null; BUF=EDG=gridBuf=FB=null; toast('The graphics driver was reset - the 3D view restarts by itself')});
glc.addEventListener('webglcontextrestored',()=>{ if(view!=='2d') loadMesh(false).catch(()=>{})});
function freeBuf(b){ if(b&&GL) for(const k of ['p','n','c','i','s']) GL.deleteBuffer(b[k])}
function glInit(){ if(GL||NOGL) return true; try{ GL=/nogl/.test(location.search)?null:glc.getContext('webgl',{antialias:true,preserveDrawingBuffer:false})}catch(e){ GL=null} if(!GL){ NOGL=true; toast('This PC has no WebGL: the 3D view shows wire lines. Everything else works the same.'); return true}
  const sh=(t,s)=>{const o=GL.createShader(t);GL.shaderSource(o,s);GL.compileShader(o);if(!GL.getShaderParameter(o,GL.COMPILE_STATUS))throw GL.getShaderInfoLog(o);return o};
  P3=GL.createProgram();GL.attachShader(P3,sh(GL.VERTEX_SHADER,VS));GL.attachShader(P3,sh(GL.FRAGMENT_SHADER,FS));GL.linkProgram(P3); GL.useProgram(P3);
  LOC={}; for(const n of ['aP','aN','aC','aI','aS']) LOC[n]=GL.getAttribLocation(P3,n); for(const n of ['uM','uPick','uHover','uLine','uEye','uA','uClip','uSec','uHat']) LOC[n]=GL.getUniformLocation(P3,n);
  GL.enable(GL.DEPTH_TEST); GL.enable(GL.POLYGON_OFFSET_FILL); GL.polygonOffset(0,2); return true}
// slow graphics (no graphics card, remote desktop): fewer pixels while the camera moves, all of them when it rests
let OW=0, OH=0, RSC=1, SLOWG=0, TICKT=0, WASRUN=false;
function resScale(s){ if(s===RSC||!OW||!GL) return; RSC=s; glc.width=Math.max(1,Math.round(OW*s)); glc.height=Math.max(1,Math.round(OH*s))}
function gl3dResize(){ const r=$('v3').getBoundingClientRect(); if(!r.width) return; const w=Math.round(r.width*DPR()),h=Math.round(r.height*DPR()); if(OW!==w||OH!==h){OW=w;OH=h;RSC=1;glc.width=w;glc.height=h;$('ov3').width=w;$('ov3').height=h} if(view!=='2d') gl3dDraw()}
window.gl3dResize=gl3dResize;
async function gl3dShow(){ if(!glInit()) return; gl3dResize(); await flushSave(); await loadMesh(!BUF)}
function mesh3dLater(){ clearTimeout(meshT); meshT=setTimeout(async()=>{ try{ await flushSave(); await loadMesh(false)}catch(e){} },300)}
function mkBuf(a){ if(!GL) return null; const b=GL.createBuffer();GL.bindBuffer(GL.ARRAY_BUFFER,b);GL.bufferData(GL.ARRAY_BUFFER,a instanceof Float32Array?a:new Float32Array(a),GL.STATIC_DRAW);return b}
let MESHJ=null; async function loadMesh(fitCam){ if(!S||!S.open||!glInit()) return; const old=new Map((MESHJ?MESHJ.items:[]).map(m=>[m.id,m])); const j=await api('/api/mesh',{have:Object.fromEntries([...old].map(([i,m])=>[i,m.key]))}); j.items=j.items.map(m=>{ if(m.tri) return m; const o=old.get(m.id); return o.cls===m.cls?o:{...o,cls:m.cls}}); MESHJ=j; if(j.issues) S.issues=j.issues; buildMesh(fitCam)}
// normals, feature edges and box of one solid: worked out once and kept with it until the solid changes
function meshPart(m,edges){ if(!m.P){ const t=m.tri, n=t.length, P=m.P=new Float32Array(t), N=m.N=new Float32Array(n); const lo=m.lo=[1e18,1e18,1e18],hi=m.hi=[-1e18,-1e18,-1e18];
    for(let q=0;q<n;q+=9){ const ux=t[q+3]-t[q],uy=t[q+4]-t[q+1],uz=t[q+5]-t[q+2],vx=t[q+6]-t[q],vy=t[q+7]-t[q+1],vz=t[q+8]-t[q+2]; let a=uy*vz-uz*vy,b=uz*vx-ux*vz,c=ux*vy-uy*vx; const l=Math.hypot(a,b,c)||1; a/=l;b/=l;c/=l; for(let v=0;v<9;v+=3){ N[q+v]=a;N[q+v+1]=b;N[q+v+2]=c}
      for(let v=0;v<9;v++){ const x=t[q+v],e=v%3; if(x<lo[e])lo[e]=x; if(x>hi[e])hi[e]=x} } }
  if(edges&&!m.E){ const t=m.tri,N=m.N,ids=new Map(),em=new Map(),E=[]; const vid=i=>{ const k=Math.round(t[i]*1000)+','+Math.round(t[i+1]*1000)+','+Math.round(t[i+2]*1000); let r=ids.get(k); if(r===undefined) ids.set(k,r=ids.size); return r};
    for(let q=0;q<t.length;q+=9){ const V=[vid(q),vid(q+3),vid(q+6)]; for(let e=0;e<3;e++){ const a=V[e],b=V[(e+1)%3],k=a<b?a*67108864+b:b*67108864+a; const r=em.get(k); if(r===undefined) em.set(k,{a:q+e*3,b:q+(e+1)%3*3,q,f:-1}); else if(r.f<0) r.f=q } }
    for(const r of em.values()) if(r.f<0||Math.abs(N[r.q]*N[r.f]+N[r.q+1]*N[r.f+1]+N[r.q+2]*N[r.f+2])<.86) E.push(t[r.a],t[r.a+1],t[r.a+2],t[r.b],t[r.b+1],t[r.b+2]); m.E=new Float32Array(E)}
  return m}
// colours, hidden items and display modes need no new mesh from the server
function buildMesh(fitCam){ if(!MESHJ||!GL&&!NOGL) return; const BY=new Map(S.items.map(i=>[i.id,i])); const j={items:MESHJ.items.filter(m=>{ const it=BY.get(m.id); return !it||!hid(it,true)})}; ID_OF=[]; IDX={};
  let nt=0,ns=0; for(const m of j.items){ nt+=m.tri.length/9; ns+=m.open/9}   // solid triangles first, then the ones detectors see through
  const P=new Float32Array(nt*9),N=new Float32Array(nt*9),C=new Float32Array(nt*9),I=new Float32Array(nt*3); let os=0,oo=ns*3;
  let lo=[1e18,1e18,1e18],hi=[-1e18,-1e18,-1e18]; const doEdges=nt<400000; let ne=0; for(const m of j.items){ meshPart(m,doEdges); if(doEdges) ne+=m.E.length}
  const E=new Float32Array(ne), EC=new Float32Array(ne), EI=new Float32Array(ne/3); let oe=0;
  j.items.forEach((m,k)=>{ ID_OF.push(m.id); IDX[m.id]=k; const it=BY.get(m.id); const col=hex2rgb(it?dispCol(it):(CLS_COL[m.cls]||'#888')), n=m.P.length, c=m.open;
    const put=(from,to,at)=>{ if(to<=from) return; P.set(m.P.subarray(from,to),at*3); N.set(m.N.subarray(from,to),at*3); for(let o=at,z=at+(to-from)/3;o<z;o++){ C[o*3]=col[0];C[o*3+1]=col[1];C[o*3+2]=col[2]; I[o]=k} };
    put(0,c,os); put(c,n,oo); os+=c/3; oo+=(n-c)/3;
    if(doEdges){ const lum=0.3*col[0]+0.59*col[1]+0.11*col[2]; const dk=lum<0.33?col.map(c=>Math.min(1,c*0.6+0.32)):col.map(c=>c*0.45); E.set(m.E,oe); for(let q=oe;q<oe+m.E.length;q+=3){ EC[q]=dk[0];EC[q+1]=dk[1];EC[q+2]=dk[2]; EI[q/3]=k} oe+=m.E.length}
    for(let e=0;e<3;e++){lo[e]=Math.min(lo[e],m.lo[e]);hi[e]=Math.max(hi[e],m.hi[e])} });
  BBOX3=j.items.map(m=>[m.lo,m.hi]);
  const SB=new Float32Array(nt*3);
  freeBuf(BUF); freeBuf(EDG); freeBuf(gridBuf); EW={p:E,c:EC,i:EI};
  BUF={p:mkBuf(P),n:mkBuf(N),c:mkBuf(C),i:mkBuf(I),s:mkBuf(SB),ids:I,count:nt*3,solid:ns*3};
  EDG=E.length?{p:mkBuf(E),n:mkBuf(new Float32Array(E.length)),c:mkBuf(EC),i:mkBuf(EI),s:mkBuf(new Float32Array(EI.length)),ids:EI,count:E.length/3}:null;
  if(!nt&&geoBB){lo=[geoBB[0],geoBB[1],0];hi=[geoBB[2],geoBB[3],1]}
  if(G&&G.window){const xs=G.window.map(p=>p[0]),ys=G.window.map(p=>p[1]);lo[0]=Math.min(lo[0],...xs);lo[1]=Math.min(lo[1],...ys);hi[0]=Math.max(hi[0],...xs);hi[1]=Math.max(hi[1],...ys);lo[2]=Math.min(lo[2],0);hi[2]=Math.max(hi[2],0)}
  if(isFinite(lo[0])&&lo[0]<1e17) BB3=[lo.slice(),hi.slice()];
  // ground grid over the extents (1 / 5 / 10 m), axes in red (X / East) and green (Y / North)
  const span=Math.max(hi[0]-lo[0],hi[1]-lo[1]); const step=span>240?20:span>120?10:span>40?5:1, g=[],gc=[],gi=[];
  const x0=Math.floor(lo[0]/step)*step-step,x1=Math.ceil(hi[0]/step)*step+step,y0=Math.floor(lo[1]/step)*step-step,y1=Math.ceil(hi[1]/step)*step+step;
  const gcol=THM.grid3;
  for(let x=x0;x<=x1+1e-9;x+=step){g.push(x,y0,0,x,y1,0)} for(let y=y0;y<=y1+1e-9;y+=step){g.push(x0,y,0,x1,y,0)}
  const al=Math.max(3,step*2); g.push(0,0,0.002,al,0,0.002, 0,0,0.002,0,al,0.002);
  for(let k=0;k<g.length/3;k++){const ax=k>=g.length/3-4;gc.push(...(ax?(k<g.length/3-2?[0.86,0.15,0.15]:[0.15,0.62,0.2]):gcol));gi.push(-5)}
  gridBuf={p:mkBuf(g),n:mkBuf(new Float32Array(g.length)),c:mkBuf(gc),i:mkBuf(gi),s:mkBuf(new Float32Array(gi.length)),count:g.length/3};
  if(fitCam&&isFinite(lo[0])) camFit(lo,hi,true);
  sel3d(); V3INFO=`${j.items.length} solids · ${nt|0} triangles`; v3text(); gl3dDraw()}
let BB3=null, V3INFO='';
function camFit(lo,hi,now){ const c=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2]; const r=Math.max(Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])/2,1);
  CT.tx=c[0];CT.ty=c[1];CT.tz=c[2];CT.dist=r/Math.sin(FOV/2)*1.05; if(now) Object.assign(CAM,CT); kick()}
function sel3d(){ if(!BUF||!GL) return; const on=new Set([...sel].map(id=>IDX[id]).filter(k=>k!==undefined));
  const f=(b)=>{ if(!b) return; const a=new Float32Array(b.count); for(let v=0;v<b.count;v++) a[v]=on.has(b.ids[v])?1:0; GL.bindBuffer(GL.ARRAY_BUFFER,b.s); GL.bufferData(GL.ARRAY_BUFFER,a,GL.STATIC_DRAW)};
  f(BUF); f(EDG); gl3dDraw()}
function eye(){ return [CAM.tx+CAM.dist*Math.cos(CAM.el)*Math.cos(CAM.az),CAM.ty+CAM.dist*Math.cos(CAM.el)*Math.sin(CAM.az),CAM.tz+CAM.dist*Math.sin(CAM.el)]}
const farOf=e=>{ const b=BB3||[[0,0,0],[1,1,1]]; let d=0; for(const i of [0,1]) for(const j of [0,1]) for(const k of [0,1]) d=Math.max(d,Math.hypot(b[i][0]-e[0],b[j][1]-e[1],b[k][2]-e[2])); return Math.max(d*1.3+30,CAM.dist*3)};
function camMat(){ const e=eye(); const f=CAM.el<0?-1:1, up=Math.abs(CAM.el)>1.55?[-f*Math.cos(CAM.az),-f*Math.sin(CAM.az),0]:[0,0,1];
  if(isOrtho()){ const h=CAM.dist*Math.tan(FOV/2), a=glc.width/Math.max(glc.height,1), b=BB3||[[0,0,0],[1,1,1]], c=[0,1,2].map(i=>(b[0][i]+b[1][i])/2), R=Math.hypot(b[1][0]-b[0][0],b[1][1]-b[0][1],b[1][2]-b[0][2])*.7+Math.hypot(c[0]-CAM.tx,c[1]-CAM.ty,c[2]-CAM.tz)+20; return m4mul(m4ortho(h*a,h,CAM.dist-R,CAM.dist+R),m4look(e,[CAM.tx,CAM.ty,CAM.tz],up))}
  return m4mul(m4persp(FOV,glc.width/Math.max(glc.height,1),Math.max(CAM.dist/60,0.0008),farOf(e)),m4look(e,[CAM.tx,CAM.ty,CAM.tz],up))}
function bindDraw(b,prim,from,to){ for(const [n,buf,sz] of [['aP',b.p,3],['aN',b.n,3],['aC',b.c,3],['aI',b.i,1],['aS',b.s,1]]){const l=LOC[n]; if(l<0) continue; GL.bindBuffer(GL.ARRAY_BUFFER,buf);GL.enableVertexAttribArray(l);GL.vertexAttribPointer(l,sz,GL.FLOAT,false,0,0)}
  const a=from||0,n=(to===undefined?b.count:to)-a; if(n>0) GL.drawArrays(prim,a,n)}
// render on demand; the camera eases to its target (damping) and keeps a little spin after a flick
let SCENE=true, REST=0; function kick(){ SCENE=true; if(!RAF) RAF=requestAnimationFrame(tick)}
function tick(){ RAF=0; if(view==='2d'||!GL&&!NOGL) return; let moving=false; const now=performance.now(), gap=now-TICKT; TICKT=now; if(WASRUN&&gap<900) SLOWG=SLOWG*.7+gap*.3;
  if(!glDrag&&(Math.abs(VEL.az)>1e-4||Math.abs(VEL.el)>1e-4)){ CT.az+=VEL.az; CT.el=Math.max(-1.565,Math.min(1.565,CT.el+VEL.el)); VEL.az*=0.88; VEL.el*=0.88; moving=true}
  for(const k of ['tx','ty','tz','az','el']){ const d=CT[k]-CAM[k]; if(Math.abs(d)>1e-5*(k==='az'||k==='el'?1:Math.max(CAM.dist,1))){ CAM[k]+=d*0.32; moving=true} else CAM[k]=CT[k] }
  const r=CT.dist/CAM.dist; if(Math.abs(r-1)>1e-4){ CAM.dist*=Math.pow(r,0.32); moving=true} else CAM.dist=CT.dist;
  const run=moving||!!glDrag; WASRUN=moving; if(!run) resScale(1); else if(RSC===1&&SLOWG>48) resScale(.6); else if(RSC===.6&&SLOWG>70) resScale(.4); const t0=performance.now(); if(SCENE||moving||!GL) render3(false); else paint3(); SCENE=false; frameTick(performance.now()-t0); if(moving) kick(); else{ if(!glDrag) SLOWG*=.5; clearTimeout(REST); if(RSC!==1) REST=setTimeout(kick,160)}}
function gl3dDraw(){ if(!GL&&!NOGL||!BUF) return; kick()}
function render3(pick){ if(!pick) paint3(); if(!GL){ if(!pick) gizmo(); return} GL.viewport(0,0,glc.width,glc.height); GL.useProgram(P3);
  GL.uniformMatrix4fv(LOC.uM,false,camMat()); GL.uniform3fv(LOC.uEye,eye()); GL.uniform1f(LOC.uPick,pick?1:0); GL.uniform1f(LOC.uHover,pick?-9:HOVER3); GL.uniform1f(LOC.uLine,0); const Z=zRange(), Q=secPlane(), M=pick?'shade':dispMode(); GL.uniform4f(LOC.uClip,Z?Z[0]:0,Z?Z[1]:0,Z?1:0,0); GL.uniform4f(LOC.uSec,...(Q||[0,0,0,0])); GL.uniform1f(LOC.uHat,!pick&&(Z||Q)&&M!=='xray'?(THM.cv3[0]<.5?1:2):0);
  if(pick) GL.clearColor(0,0,0,1); else{ const c=THM.cv3; GL.clearColor(c[0],c[1],c[2],1)}
  GL.clear(GL.COLOR_BUFFER_BIT|GL.DEPTH_BUFFER_BIT);
  GL.uniform1f(LOC.uA,1); if(!pick&&gridBuf&&view!=='elev'){ GL.uniform4f(LOC.uClip,0,0,0,0); GL.uniform1f(LOC.uLine,1); bindDraw(gridBuf,GL.LINES); GL.uniform1f(LOC.uLine,0); GL.uniform4f(LOC.uClip,Z?Z[0]:0,Z?Z[1]:0,Z?1:0,0)}
  GL.uniform1f(LOC.uA,1); if(BUF&&(M==='shade'||M==='occ'||M==='wire'&&!EDG)) bindDraw(BUF,GL.TRIANGLES,0,pick?undefined:BUF.solid);
  if(!pick&&EDG&&(M==='wire'||M==='xray'||$('edges3').checked&&RSC>.5)){ GL.uniform1f(LOC.uLine,2); bindDraw(EDG,GL.LINES); GL.uniform1f(LOC.uLine,0)}
  if(!pick&&BUF&&M!=='wire'&&(M==='xray'||BUF.solid<BUF.count)){ GL.enable(GL.BLEND); GL.blendFuncSeparate(GL.SRC_ALPHA,GL.ONE_MINUS_SRC_ALPHA,GL.ONE,GL.ONE_MINUS_SRC_ALPHA); GL.depthMask(false); GL.uniform1f(LOC.uA,M==='xray'?.2:.36); bindDraw(BUF,GL.TRIANGLES,M==='xray'?0:BUF.solid); GL.uniform1f(LOC.uA,1); GL.depthMask(true); GL.disable(GL.BLEND)}
  if(!pick) gizmo()}
function gizmo(){ const c=$('gz'); if(!c) return; const g=c.getContext('2d'), d=DPR(); if(c.width!==110*d){c.width=110*d;c.height=110*d}
  g.setTransform(d,0,0,d,0,0); g.clearRect(0,0,110,110); const ca=Math.cos(CAM.az),sa=Math.sin(CAM.az),ce=Math.cos(CAM.el),se=Math.sin(CAM.el);
  // camera basis: right = (-sin az, cos az, 0); up = (-cos az sin el, -sin az sin el, cos el)
  const P=v=>[55+36*(v[0]*-sa+v[1]*ca), 55-36*(v[0]*-ca*se+v[1]*-sa*se+v[2]*ce), v[0]*ca*ce+v[1]*sa*ce+v[2]*se];
  const ax=[[[1,0,0],'#e03131','E'],[[0,1,0],'#2f9e44','N'],[[0,0,1],'#1c7ed6','Z']].map(([v,c,t])=>[P(v),c,t]).sort((a,b)=>a[0][2]-b[0][2]);
  g.fillStyle=THM.cv3[0]<0.5?'rgba(20,26,34,.55)':'rgba(255,255,255,.6)'; g.beginPath(); g.arc(55,55,50,0,7); g.fill();
  for(const [p,c,t] of ax){ g.strokeStyle=c; g.lineWidth=2.4; g.beginPath(); g.moveTo(55,55); g.lineTo(p[0],p[1]); g.stroke(); g.fillStyle=c; g.beginPath(); g.arc(p[0],p[1],8,0,7); g.fill(); g.fillStyle='#fff'; g.font='bold 9px Segoe UI'; g.textAlign='center'; g.textBaseline='middle'; g.fillText(t,p[0],p[1]+0.5)} }
function fbo(){ if(FB&&FB.w===glc.width&&FB.h===glc.height) return FB; if(FB){ GL.deleteFramebuffer(FB.f); GL.deleteTexture(FB.t); GL.deleteRenderbuffer(FB.rb)} const f=GL.createFramebuffer(),t=GL.createTexture(),rb=GL.createRenderbuffer();
  GL.bindTexture(GL.TEXTURE_2D,t); GL.texImage2D(GL.TEXTURE_2D,0,GL.RGBA,glc.width,glc.height,0,GL.RGBA,GL.UNSIGNED_BYTE,null); GL.texParameteri(GL.TEXTURE_2D,GL.TEXTURE_MIN_FILTER,GL.NEAREST);
  GL.bindRenderbuffer(GL.RENDERBUFFER,rb); GL.renderbufferStorage(GL.RENDERBUFFER,GL.DEPTH_COMPONENT16,glc.width,glc.height);
  GL.bindFramebuffer(GL.FRAMEBUFFER,f); GL.framebufferTexture2D(GL.FRAMEBUFFER,GL.COLOR_ATTACHMENT0,GL.TEXTURE_2D,t,0); GL.framebufferRenderbuffer(GL.FRAMEBUFFER,GL.DEPTH_ATTACHMENT,GL.RENDERBUFFER,rb);
  GL.bindFramebuffer(GL.FRAMEBUFFER,null); FB={f,t,rb,w:glc.width,h:glc.height}; return FB}
function gl3dPick(px,py){ if(!BUF) return null; if(!GL){ // nearest wire line within 8 px
    let best=null,bd=8*DPR(); const M=camMat(); for(let k=0;k<EW.p.length;k+=6){ const a=proj3([EW.p[k],EW.p[k+1],EW.p[k+2]],M),b=proj3([EW.p[k+3],EW.p[k+4],EW.p[k+5]],M); if(!a||!b) continue; const d=segD(px/DPR(),py/DPR(),a,b)[0]*DPR(); if(d<bd){bd=d;best=EW.i[k/3]}} return best} const f=fbo(); GL.bindFramebuffer(GL.FRAMEBUFFER,f.f); render3(true); const d=new Uint8Array(4);
  GL.readPixels(Math.floor(px),Math.max(0,glc.height-1-Math.floor(py)),1,1,GL.RGBA,GL.UNSIGNED_BYTE,d); GL.bindFramebuffer(GL.FRAMEBUFFER,null);
  const id=d[0]+d[1]*256+d[2]*65536-1; return id>=0&&id<ID_OF.length?id:null}
function focus3d(its){ if(!BBOX3) return; let lo=[1e18,1e18,1e18],hi=[-1e18,-1e18,-1e18],n=0; for(const it of its){ const k=IDX[it.id]; if(k===undefined) continue; n++; const [a,b]=BBOX3[k]; for(let e=0;e<3;e++){lo[e]=Math.min(lo[e],a[e]);hi[e]=Math.max(hi[e],b[e])}}
  if(!n) return; const c=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2]; const r=Math.max(Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])/2,0.5);
  CT.tx=c[0];CT.ty=c[1];CT.tz=c[2];CT.dist=Math.max(r/Math.sin(FOV/2)*1.3,1.5); kick()}
window.focus3d=focus3d; window.glBusy=()=>!!(glDrag&&glDrag.h);
// the point on the plane through the target (facing the camera) under the cursor
function cursorRay(e,C){ C=C||CT; const r=glc.getBoundingClientRect(); const nx=((e.clientX-r.left)/r.width)*2-1, ny=1-((e.clientY-r.top)/r.height)*2;
  const ca=Math.cos(C.az),sa=Math.sin(C.az),ce=Math.cos(C.el),se=Math.sin(C.el); const fwd=[-ca*ce,-sa*ce,-se], right=[-sa,ca,0], up=[-ca*se,-sa*se,ce];
  const th=Math.tan(FOV/2), asp=r.width/Math.max(r.height,1); return {fwd,right,up,ox:nx*th*asp,oy:ny*th}}
glc.addEventListener('contextmenu',e=>e.preventDefault());
const gpx=e=>{ const r=glc.getBoundingClientRect(); return [(e.clientX-r.left)*glc.width/r.width,(e.clientY-r.top)*glc.height/r.height]};
const drawing3=()=>!['select','pan'].includes(mode)&&S&&S.open&&mode!=='window';
// the drawn point = the cursor ray cut with the work level (or with the top of the object under it: work plane "face")
function planeHit(e,z){ const c=cursorRay(e,CAM), o=isOrtho(), E=eye(), D=[0,1,2].map(i=>c.fwd[i]+(o?0:c.right[i]*c.ox+c.up[i]*c.oy)); if(o) for(let i=0;i<3;i++) E[i]+=(c.right[i]*c.ox+c.up[i]*c.oy)*CAM.dist; if(Math.abs(D[2])<1e-4) return view==='elev'?[E[0],E[1]]:null; if(o) return [E[0]+D[0]*(z-E[2])/D[2],E[1]+D[1]*(z-E[2])/D[2]]; const t=(z-E[2])/D[2]; return t>0&&t<CAM.dist*60+1000?[E[0]+D[0]*t,E[1]+D[1]*t]:null}
const ONTOP=['pick','entity','tpipe','cline','pipe2e','leak','valve','split','level'];   // tools that point at something: seen in 3D it is the surface under the cursor
const toolHit=e=>{ if(ONTOP.includes(mode)){ const h=hit3(e,CAM); if(h) return [h.p[0],h.p[1]]} return planeHit(e,planeZ())};
function handles3(){ const it=gripItem(); if(!it||it.lock||drawing3()) return []; const [a,b]=zr(it), xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]), x=(Math.min(...xs)+Math.max(...xs))/2,y=(Math.min(...ys)+Math.max(...ys))/2; const h=[{t:'mv',p:[x,y,(a+b)/2],it,tip:'drag to move on the plan'}]; if(['prism','vcyl','sphere'].includes(it.kind)) h.push({t:'top',p:[x,y,b],it,tip:it.kind==='sphere'?'drag to move up / down':'drag to change the height'}); if(it.kind!=='sphere') h.push({t:'bot',p:[x,y,a],it,tip:'drag to move up / down (base Z)'}); return h}
function handleAt(e){ const r=glc.getBoundingClientRect(),q=[e.clientX-r.left,e.clientY-r.top]; let b=null,bd=12; for(const h of handles3()){ const s=hpos(h); if(!s) continue; const d=Math.hypot(s[0]-q[0],s[1]-q[1]); if(d<bd){bd=d;b=h}} return b}
const hpos=h=>{ const s=proj3(h.p); if(!s) return null; if(h.t==='top') return [s[0],s[1]-20]; if(h.t==='bot') return [s[0],s[1]+20]; return s};
function dragHandle(d,e){ const it=d.h.it, z0=d.z; if(d.h.t==='mv'){ const a=planeHit({clientX:d.x0,clientY:d.y0},d.h.p[2]),b=planeHit(e,d.h.p[2]); if(!a||!b) return; let dx=b[0]-a[0],dy=b[1]-a[1]; if(e.shiftKey){ if(Math.abs(dx)>=Math.abs(dy)) dy=0; else dx=0} moveIt(it,dx-d.dx,dy-d.dy,0); d.dx=dx; d.dy=dy; $('status').textContent=`move dx ${dx.toFixed(3)}  dy ${dy.toFixed(3)} m`}
  else { const Y=z=>{const s=proj3([d.p0[0],d.p0[1],z]);return s?s[1]:NaN}, y0=Y(d.p0[2]); if(!(Math.abs(y0-Y(d.p0[2]+1))>2)) return toast('Turn the view a little: from straight above the height cannot be dragged'); let dz=0; const ty=y0+e.clientY-d.y0; for(let i=0;i<8;i++){ const y=Y(d.p0[2]+dz), k=Y(d.p0[2]+dz+.01)-y; const q=(ty-y)/k*.01; if(!isFinite(q)) return; dz+=Math.max(-20,Math.min(20,q))} const st=e.shiftKey?0.01:0.05; const [a,b]=d.z; if(d.h.t==='top'&&it.kind!=='sphere'){ const v=Math.max(a+0.01,Math.round((b+dz)/st)*st); if(it.mode==='hole'){ it.z1=r4(v)} else it.z1=r4(v); $('v3t').textContent=`height ${(v-a).toFixed(2)} m · top ${v.toFixed(2)} m  (Shift = 1 cm)`} else { const v=Math.round((a+dz)/st)*st; const now=zr(it)[0]; if(it.parent&&it.mode!=='hole'){it.parent='';it.mode='solid'} if(it.mode==='hole') it.z0=r4(Math.min(v,it.z1-0.01)); else moveIt(it,0,0,v-now); $('v3t').textContent=`base ${v.toFixed(2)} m  (Shift = 1 cm)`} }
  it.fp=fpOf(it); d.h.p=handles3().find(h=>h.t===d.h.t)?.p||d.h.p; draw(); kick()}
glc.addEventListener('pointerdown',e=>{ try{glc.setPointerCapture(e.pointerId)}catch(x){} if(document.activeElement&&document.activeElement!==document.body) document.activeElement.blur(); hidePopup(); IN3=true; if(SPACE.down) SPACE.used=true; VEL.az=VEL.el=0; $('tip3').style.display='none'; const h=e.button===0?handleAt(e):null;
  glDrag={x:e.clientX,y:e.clientY,x0:e.clientX,y0:e.clientY,b:e.button,pan:view==='elev'||e.button===1||SPACE.down||e.shiftKey&&!drawing3(),moved:false,t:performance.now()}; if(h) Object.assign(glDrag,{h,p0:h.p.slice(),snap0:plain(),z:zr(h.it),dx:0,dy:0}); glc.style.cursor=h?'move':glDrag.pan?'move':drawing3()?'crosshair':'grabbing'});
glc.addEventListener('pointercancel',()=>{glDrag=null}); window.addEventListener('blur',()=>{ const d=glDrag; glDrag=null; if(d&&d.h&&d.moved){ restore(d.snap0)} });
glc.addEventListener('pointerup',e=>{ if(!glDrag) return; const d=glDrag; glDrag=null; glc.style.cursor=drawing3()?'crosshair':'grab'; if(view==='2d') return;
  if(d.h){ if(d.moved){ HIST.record(d.snap0,'Edit in 3D'); detach(new Set([d.h.it.id])); if(d.h.it.kind==='prism') d.h.it.outline=[]; changed(); toast('Edited - Ctrl+Z to undo'); return} }
  if(d.moved){ if(!d.pan&&performance.now()-d.t>60){ /* keep the flick */ } else {VEL.az=VEL.el=0} return}
  if(d.b===2){ const k=gl3dPick(...gpx(e)); if(drafting()) return draftMenu(mouse,e); if(drawing3()) return setMode('select'); if(k!==null&&!sel.has(ID_OF[k])){ sel=new Set([ID_OF[k]]); renderTable(); draw(); sel3d()} return itemMenu(mouse||[0,0],e,k===null?null:ID_OF[k])}
  if(d.b!==0) return; if(drawing3()&&view==='elev') return toast('Draw in the plan or in the 3D view; the elevation is for checking and changing heights');
  if(drawing3()){ if(PREF.plane==='face'&&!drafting()&&!ONTOP.includes(mode)){ const k=gl3dPick(...gpx(e)); const it=k===null?null:S.items.find(i=>i.id===ID_OF[k]); if(it) setPlane(zr(it)[1],true)} const w=toolHit(e); if(!w) return toast('The work level is not under the cursor - turn the view',true); mouse=w; return toolClick(aim(w).slice(),w,e)}
  const k=gl3dPick(...gpx(e)), id=k===null?null:ID_OF[k], add=e.shiftKey||e.ctrlKey||e.metaKey; if(!add) sel.clear(); zoneSel=null; leakSel.clear(); const it=id&&S.items.find(i=>i.id===id); if(it&&!it.lock){ const ids=e.altKey?[id]:withGroups([id]); sel.has(id)&&add?ids.forEach(i=>sel.delete(i)):ids.forEach(i=>sel.add(i)); showRow(it)}
  if(mode==='pan') setMode('select'); renderTable(); draw(); sel3d(); kick()});
glc.addEventListener('pointermove',e=>{ IN3=true; SHIFT=e.shiftKey; if(!glDrag){ if(view==='elev') elevHover(e); const w=view==='elev'?null:drawing3()?toolHit(e):planeHit(e,planeZ()); if(w){ mouse=w; if(drawing3()){ if(snapOn()) requestSnap(w); if(mode==='pick') requestPick(w); aim(w); toolHover(w); hud(); drawTop(); kick(); if(window.statusBar) statusBar(true)} else if(window.statusBar) statusBar(true)}
    const h=handleAt(e); if(h){ glc.style.cursor='move'; const t=$('tip3'),vr=$('v3').getBoundingClientRect(); t.textContent=h.tip; t.style.display='block'; t.style.left=(e.clientX-vr.left+14)+'px'; t.style.top=(e.clientY-vr.top+16)+'px'; clearTimeout(hoverT); return}
    clearTimeout(hoverT); if(drawing3()){ glc.style.cursor='crosshair'; $('tip3').style.display='none'; return} hoverT=setTimeout(()=>hover3(e),45); return}
  const dx=e.clientX-glDrag.x,dy=e.clientY-glDrag.y; if(Math.abs(e.clientX-glDrag.x0)+Math.abs(e.clientY-glDrag.y0)>TOL.click) glDrag.moved=true; glDrag.x=e.clientX; glDrag.y=e.clientY; if(!glDrag.moved) return; if(glDrag.h) return dragHandle(glDrag,e);
  if(glDrag.pan){ const r=glc.getBoundingClientRect(); const wpp=2*CT.dist*Math.tan(FOV/2)/Math.max(r.height,1); const c=cursorRay(e);
    for(let i=0;i<3;i++){ const m=(-dx*c.right[i]+dy*c.up[i])*wpp; const k=['tx','ty','tz'][i]; CT[k]+=m; CAM[k]+=m } kick() }
  else { const da=-dx*0.0075, de=dy*0.0075; CT.az+=da; CT.el=Math.max(-1.565,Math.min(1.565,CT.el+de)); VEL.az=da*0.6; VEL.el=de*0.6; kick()} });
// ---------------------------------------------------------------- overlay: draft, exact preview, snap mark, handles, wire fallback
function proj3(p,M){ M=M||camMat(); const w=M[3]*p[0]+M[7]*p[1]+M[11]*p[2]+M[15]; if(w<=1e-6) return null; const d=DPR(); return [(M[0]*p[0]+M[4]*p[1]+M[8]*p[2]+M[12])/w*OW/2/d+OW/2/d, OH/2/d-(M[1]*p[0]+M[5]*p[1]+M[9]*p[2]+M[13])/w*OH/2/d]}
function ov3Later(){ if(view!=='2d'&&!RAF) RAF=requestAnimationFrame(tick)}
function paint3(){ const o=$('ov3'); if(!o.width) return; const g=o.getContext('2d'),d=DPR(),M=camMat(); g.setTransform(d,0,0,d,0,0); g.clearRect(0,0,o.width/d,o.height/d); if(!S||!S.open) return; const P=p=>proj3(p,M);
  const line=(pts,close,col,w,dash)=>{ g.strokeStyle=col; g.lineWidth=w||1.5; g.setLineDash(dash||[]); g.beginPath(); let on=false; for(const p of close?[...pts,pts[0]]:pts){ const s=P(p); if(!s){on=false;continue} on?g.lineTo(s[0],s[1]):g.moveTo(s[0],s[1]); on=true} g.stroke(); g.setLineDash([])};
  const wire=(it,col)=>{ const [a,b]=zr(it); if(it.kind==='run'&&it.cls==='pipe'||it.kind==='run'){ line(it.path,false,col,Math.max(2,it.od/(2*CAM.dist*Math.tan(FOV/2)/Math.max(glc.height/d,1)))); return} if(it.kind==='ref') return line(it.path,!!it.closed,col,1.6,[8,4]); if(it.kind==='mark'){ const r=tolW(7); line([[it.x-r,it.y,it.z],[it.x+r,it.y,it.z]],false,col,2); return line([[it.x,it.y-r,it.z],[it.x,it.y+r,it.z]],false,col,2)} for(const h of it.holes||[]) for(const z of [a,b]) line(h.map(p=>[p[0],p[1],z]),true,col,1); const f=it.fp||fpOf(it); line(f.map(p=>[p[0],p[1],a]),true,col); line(f.map(p=>[p[0],p[1],b]),true,col); const n=f.length>12?Math.ceil(f.length/8):1; for(let i=0;i<f.length;i+=n) line([[f[i][0],f[i][1],a],[f[i][0],f[i][1],b]],false,col,1)};
  if(NOGL&&EW){ g.lineWidth=1; const on=new Set([...sel].map(i=>IDX[i])); let last=''; for(let k=0;k<EW.p.length;k+=6){ const a=P([EW.p[k],EW.p[k+1],EW.p[k+2]]),b=P([EW.p[k+3],EW.p[k+4],EW.p[k+5]]); if(!a||!b) continue; const i=k/3,c=on.has(EW.i[i])?'#0284c7':`rgb(${EW.c[k]*255|0},${EW.c[k+1]*255|0},${EW.c[k+2]*255|0})`; if(c!==last){g.strokeStyle=c;last=c} g.beginPath(); g.moveTo(a[0],a[1]); g.lineTo(b[0],b[1]); g.stroke()} }
  for(const z of S.zones||[]){ const col=z.kind==='null'?'#868e96':'#1c64f2',f=[[z.x0,z.y0],[z.x1,z.y0],[z.x1,z.y1],[z.x0,z.y1]]; for(const h of [+z.z0,+z.z1]) line(f.map(p=>[...p,h]),true,col,z.id===zoneSel?2:1,[7,5]); for(const p of f) line([[...p,+z.z0],[...p,+z.z1]],false,col,1,[7,5])}
  for(const it of S.items) if(isRef(it)&&it.include&&!hid(it)) wire(it,sel.has(it.id)?'#0284c7':colOf(it)); if(GHOST) for(const it of GHOST.items.slice(0,300)) wire(it,'#e8590c');
  for(const l of S.leaks){ if(!zIn(l.z)) continue; const s=P([l.x,l.y,l.z]); if(s){ g.beginPath(); g.arc(s[0],s[1],l.confirmed?4:3,0,7); g.fillStyle=l.confirmed?'#d6336c':'#fab005'; g.fill()} }
  if(!drawing3()){ for(const h of handles3()){ const s=hpos(h); if(!s) continue; const b=P(h.p); g.strokeStyle='#0284c7'; g.lineWidth=2; if(h.t!=='mv'&&b){ g.beginPath(); g.moveTo(b[0],b[1]); g.lineTo(s[0],s[1]); g.stroke()} g.beginPath(); if(h.t==='mv') g.rect(s[0]-6,s[1]-6,12,12); else { const k=h.t==='top'?-1:1; g.moveTo(s[0]-7,s[1]-k*4); g.lineTo(s[0]+7,s[1]-k*4); g.lineTo(s[0],s[1]+k*8); g.closePath()} g.fillStyle='#0284c7'; g.fill(); g.strokeStyle='#fff'; g.lineWidth=1.3; g.stroke()} if(glDrag&&glDrag.h) wire(glDrag.h.it,'#e8590c'); else if(drag&&drag.moved) for(const it of selItems().slice(0,50)) wire(it,'#e8590c'); return}
  const z=planeZ(), at=p=>[p[0],p[1],p.length>2?p[2]:z], cur=mouse&&AIM?AIM.p:null;
  if(PT){ for(const it of previewItems()) wire(it,CLS_COL[it.cls]||'#e8590c'); const D=ptPreview(); if(D.length>1&&!PT.t.zone) line(D.map(at),false,'#e8590c',1.3,[6,4]); if(D.length>1&&PT.t.zone){ const f=box2(D[0],D[1]); for(const h of ['z0','z1']) line(f.map(p=>[...p,opt(mode,h)]),true,'#1c64f2')} }
  else { const D=route.length?route:draft; if(D.length){ line([...D.map(at),...(cur?[[cur[0],cur[1],at(D[D.length-1])[2]]]:[])],false,route.length?'#1971c2':'#e8590c',2)} if(MAG&&MAG.pts) line(MAG.pts.map(at),false,'#2b8a3e',3,[7,4]); if(chainsPv&&chainsPv.length) line(chainsPv[chainIdx%chainsPv.length].map(at),false,'#2b8a3e',3,[7,4]); if(mode==='pick'&&hover) line(hover.pts.map(at),true,'#e8590c',2); if(xform&&xform.base&&cur){ const b=xform.base; line([at(b),at(cur)],false,'#e8590c',1.3,[5,4]); if(['move','copy'].includes(xform.kind)) for(const it of selItems().slice(0,60)){ const c=JSON.parse(JSON.stringify(it)); moveIt(c,cur[0]-b[0],cur[1]-b[1],0); c.fp=fpOf(c); wire(c,'#e8590c')} } }
  for(const q of GUIDES) line(q.map(at),false,'#0ca678',1,[3,4]);
  if(cur&&IN3){ const s=P([cur[0],cur[1],z]); if(s){ const f=P([cur[0],cur[1],0]); if(f&&Math.abs(z)>1e-6) line([[cur[0],cur[1],0],[cur[0],cur[1],z]],false,'#0ca678',1,[2,3]); g.strokeStyle='#d9480f'; g.lineWidth=2; g.beginPath(); glyphPath(g,AIM.kind||'',s[0],s[1],6); g.stroke()} } }
glc.addEventListener('mouseleave',()=>{ IN3=false; clearTimeout(hoverT); setHover(null,'3d'); $('tip3').style.display='none'});
function hover3(e){ if(view==='2d'||!BUF||glDrag) return; const r=glc.getBoundingClientRect(); const k=gl3dPick(...gpx(e)); const t=$('tip3');
  setHover(k===null?null:ID_OF[k],'3d'); if(k===null){ t.style.display='none'; glc.style.cursor='grab'; return} const it=S.items.find(i=>i.id===ID_OF[k]); if(!it){t.style.display='none';return} const [a,b]=zr(it);
  t.innerHTML=`<b>${esc(it.name||it.id)}</b> · ${esc(it.cls)} · Z ${a.toFixed(2)}–${b.toFixed(2)} m`; t.style.display='block';
  const vr=$('v3').getBoundingClientRect(); t.style.left=Math.min(e.clientX-vr.left+14,vr.width-t.offsetWidth-6)+'px'; t.style.top=(e.clientY-vr.top+16)+'px'; glc.style.cursor='pointer'}
glc.addEventListener('dblclick',e=>{ if(drawing3()){ if(PT&&!needN(PT.t)&&PT.pts.length>=PT.t.min) ptCommit(); else finishTool(); return} const r=glc.getBoundingClientRect(); const k=gl3dPick(...gpx(e));
  if(k===null) return loadMesh(true); const id=ID_OF[k]; const it=S.items.find(i=>i.id===id); if(it) focus3d([it])});
// where the ray under the cursor meets the model first (what is cut away by the Z slice or the section does not count): {p, id, t}
function rayOf(e,C){ C=C||CT; const c=cursorRay(e,C), o=isOrtho(), D=[0,1,2].map(i=>c.fwd[i]+(o?0:c.right[i]*c.ox+c.up[i]*c.oy)), E=[C.tx+C.dist*Math.cos(C.el)*Math.cos(C.az),C.ty+C.dist*Math.cos(C.el)*Math.sin(C.az),C.tz+C.dist*Math.sin(C.el)];
  if(o) for(let i=0;i<3;i++) E[i]+=(c.right[i]*c.ox+c.up[i]*c.oy)*C.dist-c.fwd[i]*1e4; return {E,D,fwd:c.fwd}}
function hit3(e,C){ if(!MESHJ||!S) return null; const {E,D}=rayOf(e,C), Z=zRange(), Q=secPlane(), BY=new Map(S.items.map(i=>[i.id,i])), I=D.map(v=>1/(Math.abs(v)<1e-12?1e-12:v)); let best=null;
  for(const m of MESHJ.items){ if(!m.P||!m.P.length) continue; const it=BY.get(m.id); if(it&&hid(it,true)) continue; let t0=0,t1=best?best.t:1e18; for(let k=0;k<3&&t0<=t1;k++){ const a=(m.lo[k]-1e-4-E[k])*I[k],b=(m.hi[k]+1e-4-E[k])*I[k]; t0=Math.max(t0,Math.min(a,b)); t1=Math.min(t1,Math.max(a,b))} if(t0>t1) continue;
    const P=m.P; for(let q=0;q<P.length;q+=9){ const ax=P[q],ay=P[q+1],az=P[q+2],ux=P[q+3]-ax,uy=P[q+4]-ay,uz=P[q+5]-az,vx=P[q+6]-ax,vy=P[q+7]-ay,vz=P[q+8]-az, hx=D[1]*vz-D[2]*vy,hy=D[2]*vx-D[0]*vz,hz=D[0]*vy-D[1]*vx, d=ux*hx+uy*hy+uz*hz; if(d>-1e-14&&d<1e-14) continue; const sx_=E[0]-ax,sy_=E[1]-ay,sz=E[2]-az,u=(sx_*hx+sy_*hy+sz*hz)/d; if(u<-1e-9||u>1+1e-9) continue; const gx=sy_*uz-sz*uy,gy=sz*ux-sx_*uz,gz=sx_*uy-sy_*ux,v=(D[0]*gx+D[1]*gy+D[2]*gz)/d; if(v<-1e-9||u+v>1+1e-9) continue; const t=(vx*gx+vy*gy+vz*gz)/d; if(t<=1e-6||best&&t>=best.t) continue; const p=[E[0]+D[0]*t,E[1]+D[1]*t,E[2]+D[2]*t]; if(Z&&(p[2]<Z[0]||p[2]>Z[1])||Q&&Q[3]>.5&&p[0]*Q[0]+p[1]*Q[1]>Q[2]) continue; best={t,p,id:m.id}} }
  return best}
// The wheel goes towards what is under the cursor, a surface of the model or the ground, down to a few millimetres. The centre of the view
// moves to that depth, so turning and panning afterwards work around the part that is looked at; where nothing is drawn it flies on.
const NEAREST=.01; let ZHIT=null;
glc.addEventListener('wheel',e=>{ e.preventDefault(); const f=Math.pow(1.0018,Math.max(-600,Math.min(600,e.deltaY*(e.deltaMode===1?33:e.deltaMode===2?400:1)))), o=isOrtho(), R=BB3?Math.hypot(BB3[1][0]-BB3[0][0],BB3[1][1]-BB3[0][1],BB3[1][2]-BB3[0][2]):100, far=Math.max(R*8,200);
  if(o){ const c=cursorRay(e), nd=Math.max(NEAREST,Math.min(CT.dist*f,far)), k=CT.dist-nd; for(let i=0;i<3;i++) CT[['tx','ty','tz'][i]]+=(c.right[i]*c.ox+c.up[i]*c.oy)*k; CT.dist=nd; return kick()}
  // the same point for the whole turn of the wheel: the camera moves under the cursor meanwhile
  const now=performance.now(), {E,D,fwd}=rayOf(e); let P=ZHIT&&now-ZHIT.t<400&&Math.hypot(e.clientX-ZHIT.x,e.clientY-ZHIT.y)<3?ZHIT.P:undefined;
  if(P===undefined){ const h=hit3(e); P=h?h.p:null; if(!P&&D[2]<-.02){ const t=-E[2]/D[2]; if(t>0&&t<R*4+50) P=[E[0]+D[0]*t,E[1]+D[1]*t,0]} }
  ZHIT={t:now,x:e.clientX,y:e.clientY,P}; let w=P?(P[0]-E[0])*fwd[0]+(P[1]-E[1])*fwd[1]+(P[2]-E[2])*fwd[2]:0;
  if(!P||w<=0){ const s=f<1?Math.max(CT.dist,R*.05)*(1-f):0; if(f<1){ for(let i=0;i<3;i++) CT[['tx','ty','tz'][i]]+=D[i]*s; return kick()} P=[E[0]+D[0]*CT.dist,E[1]+D[1]*CT.dist,E[2]+D[2]*CT.dist]; w=CT.dist}
  const g=Math.max(NEAREST,Math.min(w*f,far))/w; for(let i=0;i<3;i++) E[i]=P[i]+(E[i]-P[i])*g; w*=g; const old=CT.dist; CT.dist=w; CT.tx=E[0]+fwd[0]*w; CT.ty=E[1]+fwd[1]*w; CT.tz=E[2]+fwd[2]*w;
  // the eased camera keeps its eye while the centre changes its depth, so nothing jumps
  const x=eye(), q=Math.max(CAM.dist*w/old,NEAREST), F=[-Math.cos(CAM.el)*Math.cos(CAM.az),-Math.cos(CAM.el)*Math.sin(CAM.az),-Math.sin(CAM.el)], q2=q/g; CAM.dist=q2; CAM.tx=x[0]+F[0]*q2; CAM.ty=x[1]+F[1]*q2; CAM.tz=x[2]+F[2]*q2; kick()},{passive:false});
function gl3dDrawIfOpen(){ if(view!=='2d') gl3dDraw() }
"""
