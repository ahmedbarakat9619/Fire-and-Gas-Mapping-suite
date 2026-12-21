# JavaScript of the 3D preview tab: plain WebGL 1 (no libraries, works offline). Orbit / pan / zoom, colours by
# class, click a solid to select its row. Mesh comes from /api/mesh (same faces as the 3D DXF export).
JS_3D = r"""
let GL=null,P3=null,PK=null,BUF=null,ID_OF=[],CAM={tx:0,ty:0,tz:0,dist:50,az:-0.9,el:0.75},meshT=null,glDrag=null,gridBuf=null,FB=null;
const glc=$('gl');
function hex2rgb(h){h=(h||'#888888').replace('#','');if(h.length===3)h=h.split('').map(c=>c+c).join('');const n=parseInt(h,16);return [(n>>16&255)/255,(n>>8&255)/255,(n&255)/255]}
function m4mul(a,b){const o=new Float32Array(16);for(let i=0;i<4;i++)for(let j=0;j<4;j++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+j]*b[i*4+k];o[i*4+j]=s}return o}
function m4persp(fov,asp,n,f){const t=1/Math.tan(fov/2),o=new Float32Array(16);o[0]=t/asp;o[5]=t;o[10]=(f+n)/(n-f);o[11]=-1;o[14]=2*f*n/(n-f);return o}
function m4look(e,c,u){const z=norm([e[0]-c[0],e[1]-c[1],e[2]-c[2]]),x=norm(cross(u,z)),y=cross(z,x);const o=new Float32Array(16);
  o[0]=x[0];o[4]=x[1];o[8]=x[2];o[1]=y[0];o[5]=y[1];o[9]=y[2];o[2]=z[0];o[6]=z[1];o[10]=z[2];o[12]=-dot(x,e);o[13]=-dot(y,e);o[14]=-dot(z,e);o[15]=1;return o}
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],norm=a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l]};
const VS=`attribute vec3 aP;attribute vec3 aN;attribute vec3 aC;attribute float aI;uniform mat4 uM;uniform float uSel;uniform float uPick;varying vec3 vC;
void main(){gl_Position=uM*vec4(aP,1.0);
 if(uPick>0.5){float i=aI+1.0;vC=vec3(mod(i,256.0),mod(floor(i/256.0),256.0),floor(i/65536.0))/255.0;}
 else{vec3 L=normalize(vec3(0.35,0.55,0.9));float d=abs(dot(normalize(aN),L));vec3 c=aC;if(abs(aI-uSel)<0.5)c=mix(c,vec3(0.1,0.45,1.0),0.65);vC=c*(0.45+0.55*d);}}`;
const FS=`precision mediump float;varying vec3 vC;void main(){gl_FragColor=vec4(vC,1.0);}`;
function glInit(){ if(GL) return true; GL=glc.getContext('webgl',{antialias:true,preserveDrawingBuffer:true}); if(!GL){toast('WebGL is not available in this browser',true);return false}
  const sh=(t,s)=>{const o=GL.createShader(t);GL.shaderSource(o,s);GL.compileShader(o);if(!GL.getShaderParameter(o,GL.COMPILE_STATUS))throw GL.getShaderInfoLog(o);return o};
  P3=GL.createProgram();GL.attachShader(P3,sh(GL.VERTEX_SHADER,VS));GL.attachShader(P3,sh(GL.FRAGMENT_SHADER,FS));GL.linkProgram(P3);
  GL.enable(GL.DEPTH_TEST); return true}
function gl3dResize(){ const r=$('v3').getBoundingClientRect(); if(!r.width) return; glc.width=r.width*DPR(); glc.height=r.height*DPR(); FB=null; if(view!=='2d') gl3dDraw()}
window.gl3dResize=gl3dResize;
async function gl3dShow(){ if(!glInit()) return; gl3dResize(); await flushSave(); await loadMesh(true)}
function mesh3dLater(){ clearTimeout(meshT); meshT=setTimeout(()=>loadMesh(false),500)}
async function loadMesh(fitCam){ if(!S||!S.open) return; const j=await api('/api/mesh'); ID_OF=[]; const P=[],N=[],C=[],I=[]; let lo=[1e18,1e18,1e18],hi=[-1e18,-1e18,-1e18];
  j.items.forEach((m,k)=>{ ID_OF.push(m.id); const it=S.items.find(i=>i.id===m.id); const col=hex2rgb(it?colOf(it):(CLS_COL[m.cls]||'#888')); const t=m.tri;
    for(let q=0;q<t.length;q+=9){ const a=[t[q],t[q+1],t[q+2]],b=[t[q+3],t[q+4],t[q+5]],c=[t[q+6],t[q+7],t[q+8]]; const n=norm(cross([b[0]-a[0],b[1]-a[1],b[2]-a[2]],[c[0]-a[0],c[1]-a[1],c[2]-a[2]]));
      for(const p of [a,b,c]){P.push(p[0],p[1],p[2]);N.push(n[0],n[1],n[2]);C.push(col[0],col[1],col[2]);I.push(k);for(let e=0;e<3;e++){lo[e]=Math.min(lo[e],p[e]);hi[e]=Math.max(hi[e],p[e])}}}});
  const mk=a=>{const b=GL.createBuffer();GL.bindBuffer(GL.ARRAY_BUFFER,b);GL.bufferData(GL.ARRAY_BUFFER,new Float32Array(a),GL.STATIC_DRAW);return b};
  BUF={p:mk(P),n:mk(N),c:mk(C),i:mk(I),count:P.length/3};
  if(!P.length&&geoBB){lo=[geoBB[0],geoBB[1],0];hi=[geoBB[2],geoBB[3],1]}
  if(G&&G.window){const xs=G.window.map(p=>p[0]),ys=G.window.map(p=>p[1]);lo[0]=Math.min(lo[0],...xs);lo[1]=Math.min(lo[1],...ys);hi[0]=Math.max(hi[0],...xs);hi[1]=Math.max(hi[1],...ys)}
  // ground grid (1 m or 5 m) over the extents
  const step=(hi[0]-lo[0])>120?10:(hi[0]-lo[0])>40?5:1, g=[],gn=[],gc=[],gi=[]; const x0=Math.floor(lo[0]/step)*step,x1=Math.ceil(hi[0]/step)*step,y0=Math.floor(lo[1]/step)*step,y1=Math.ceil(hi[1]/step)*step;
  for(let x=x0;x<=x1+1e-9;x+=step){g.push(x,y0,0,x,y1,0)} for(let y=y0;y<=y1+1e-9;y+=step){g.push(x0,y,0,x1,y,0)}
  g.push(0,0,0,Math.max(3,step*2),0,0, 0,0,0,0,Math.max(3,step*2),0);
  for(let k=0;k<g.length/3;k++){gn.push(0,0,1);const ax=k>=g.length/3-4;gc.push(...(ax?(k<g.length/3-2?[0.85,0.1,0.1]:[0.1,0.6,0.1]):[0.82,0.85,0.88]));gi.push(-5)}
  gridBuf={p:mk(g),n:mk(gn),c:mk(gc),i:mk(gi),count:g.length/3};
  if(fitCam&&isFinite(lo[0])){CAM.tx=(lo[0]+hi[0])/2;CAM.ty=(lo[1]+hi[1])/2;CAM.tz=Math.max(0,(lo[2]+hi[2])/2*0.5);CAM.dist=Math.max(hi[0]-lo[0],hi[1]-lo[1],5)*1.25}
  $('status').textContent=`3D: ${j.items.length} solids, ${BUF.count/3|0} triangles`; gl3dDraw()}
function camMat(){ const e=[CAM.tx+CAM.dist*Math.cos(CAM.el)*Math.cos(CAM.az),CAM.ty+CAM.dist*Math.cos(CAM.el)*Math.sin(CAM.az),CAM.tz+CAM.dist*Math.sin(CAM.el)];
  return m4mul(m4persp(0.8,glc.width/Math.max(glc.height,1),Math.max(CAM.dist/500,0.01),CAM.dist*20),m4look(e,[CAM.tx,CAM.ty,CAM.tz],[0,0,1]))}
function bindDraw(b,pick,prim){ const L=n=>GL.getAttribLocation(P3,n); for(const [n,buf,sz] of [['aP',b.p,3],['aN',b.n,3],['aC',b.c,3],['aI',b.i,1]]){const l=L(n);GL.bindBuffer(GL.ARRAY_BUFFER,buf);GL.enableVertexAttribArray(l);GL.vertexAttribPointer(l,sz,GL.FLOAT,false,0,0)}
  GL.drawArrays(prim,0,b.count)}
function gl3dDraw(pick){ if(!GL||!BUF) return; GL.viewport(0,0,glc.width,glc.height); GL.useProgram(P3);
  GL.uniformMatrix4fv(GL.getUniformLocation(P3,'uM'),false,camMat());
  const sid=[...sel].map(id=>ID_OF.indexOf(id)).filter(k=>k>=0); GL.uniform1f(GL.getUniformLocation(P3,'uSel'),sid.length?sid[0]:-9);
  GL.uniform1f(GL.getUniformLocation(P3,'uPick'),pick?1:0);
  if(pick) GL.clearColor(0,0,0,1); else{ const c=THM.cv3; GL.clearColor(c[0],c[1],c[2],1)}
  GL.clear(GL.COLOR_BUFFER_BIT|GL.DEPTH_BUFFER_BIT);
  if(!pick&&gridBuf) bindDraw(gridBuf,false,GL.LINES);
  bindDraw(BUF,pick,GL.TRIANGLES)}
function gl3dPick(px,py){ gl3dDraw(true); const d=new Uint8Array(4); GL.readPixels(px,glc.height-py,1,1,GL.RGBA,GL.UNSIGNED_BYTE,d); gl3dDraw(false);
  const id=d[0]+d[1]*256+d[2]*65536-1; return id>=0&&id<ID_OF.length?ID_OF[id]:null}
glc.addEventListener('contextmenu',e=>e.preventDefault());
glc.addEventListener('mousedown',e=>{glDrag={x:e.clientX,y:e.clientY,b:e.button,shift:e.shiftKey,moved:false};glc.style.cursor='grabbing'});
window.addEventListener('mouseup',e=>{ if(!glDrag) return; const d=glDrag; glDrag=null; glc.style.cursor='grab'; if(d.moved||view==='2d') return;
  const r=glc.getBoundingClientRect(); const id=gl3dPick((e.clientX-r.left)*DPR(),(e.clientY-r.top)*DPR());
  if(!e.shiftKey) sel.clear(); if(id){sel.add(id); const it=S.items.find(i=>i.id===id); if(it) showRow(it); toast(id+(it?' · '+it.cls+' · Z '+(+it.z0||it.z||0).toFixed(2)+' → '+(+it.z1||it.z||0).toFixed(2)+' m':''))} renderTable(); gl3dDraw()});
glc.addEventListener('mousemove',e=>{ if(!glDrag) return; const dx=e.clientX-glDrag.x,dy=e.clientY-glDrag.y; if(Math.abs(dx)+Math.abs(dy)>2) glDrag.moved=true; glDrag.x=e.clientX; glDrag.y=e.clientY;
  if(glDrag.b===2||glDrag.b===1||glDrag.shift){ const s=CAM.dist*0.0016; const ca=Math.cos(CAM.az),sa=Math.sin(CAM.az);
    CAM.tx+=(sa*dx-ca*Math.sin(CAM.el)*dy)*s*-1; CAM.ty+=(-ca*dx-sa*Math.sin(CAM.el)*dy)*s*-1; CAM.tz+=Math.cos(CAM.el)*dy*s }
  else { CAM.az-=dx*0.008; CAM.el=Math.max(-0.1,Math.min(1.55,CAM.el+dy*0.008)) } gl3dDraw()});
glc.addEventListener('wheel',e=>{e.preventDefault();CAM.dist*=e.deltaY<0?1/1.15:1.15;gl3dDraw()},{passive:false});
function gl3dDrawIfOpen(){ if(view!=='2d') gl3dDraw() }
resize(); init();
"""
