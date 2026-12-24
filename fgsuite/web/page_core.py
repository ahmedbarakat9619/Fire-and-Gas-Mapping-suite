# Pure JavaScript core of the drawing page: no DOM, no server. It runs in the page and in node (tests/ui/core_test.js).
#   FGCore.Emitter       events                                 FGCore.CommandStack  undo / redo of whole model states
#   FGCore.ToolMachine   Idle -> Armed -> Active -> Preview -> commit / cancel, with a list of allowed steps
#   FGCore.PathDraft     the smart polyline while it is drawn (line / arc sides, back, close)
#   FGCore.geo           bulge arcs, offsets, polygon tests     FGCore.num           lengths, units and simple arithmetic
JS_CORE = r"""
const FGCore=(()=>{
class Emitter{ constructor(){this._h={}} on(e,f){(this._h[e]=this._h[e]||[]).push(f); return ()=>this.off(e,f)} off(e,f){this._h[e]=(this._h[e]||[]).filter(x=>x!==f)}
 emit(e,d){ for(const f of (this._h[e]||[]).slice()) try{f(d)}catch(x){ if(typeof console!=='undefined') console.error('listener of '+e,x)} } }

// Every command stores the complete state from before it, so undo can never leave half a change or an orphan id.
class CommandStack extends Emitter{
 constructor(get,put,limit){ super(); this.get=get; this.put=put; this.limit=limit||200; this.done=[]; this.undone=[]; this.labels=[]; this.relabels=[]}
 record(state,label){ this.done.push(state); this.labels.push(label||''); if(this.done.length>this.limit){this.done.shift(); this.labels.shift()} this.undone.length=0; this.relabels.length=0; this.emit('change',{type:'record',label:label||''})}
 mark(label){ this.record(this.get(),label)}
 drop(){ this.labels.pop(); const s=this.done.pop(); this.emit('change',{type:'drop'}); return s}          // the command did nothing after all
 abort(){ if(this.done.length){ const s=this.drop(); if(s!==this.get()) this.put(s)} }                       // it failed half way: put everything back
 // fn may be async. An exception (or the answer false) takes everything back.
 async transact(label,fn){ this.mark(label); const n=this.done.length; try{ const r=await fn(); if(r===false&&this.done.length===n) this.abort(); return r}catch(e){ if(this.done.length===n) this.abort(); throw e} }
 _go(a,la,b,lb){ const cur=this.get(); while(a.length&&a[a.length-1]===cur){a.pop();la.pop()} if(!a.length) return null; const s=a.pop(),l=la.pop(); b.push(cur); lb.push(l); this.put(s); return l||'change'}
 undo(){ const l=this._go(this.done,this.labels,this.undone,this.relabels); if(l!==null) this.emit('change',{type:'undo',label:l}); return l}
 redo(){ const l=this._go(this.undone,this.relabels,this.done,this.labels); if(l!==null) this.emit('change',{type:'redo',label:l}); return l}
 clear(){ this.done.length=this.undone.length=this.labels.length=this.relabels.length=0; this.emit('change',{type:'clear'})} }

const STEPS={Idle:['Armed','Editing'],Armed:['Active','Preview','Idle','Armed','Editing'],Active:['Preview','Active','Armed','Idle'],Preview:['Active','Armed','Idle','Preview'],Editing:['Idle','Armed']};
class ToolMachine extends Emitter{
 constructor(){ super(); this.state='Idle'; this.tool=null; this.tools={}}
 register(name,def){ if(this.tools[name]) throw new Error('tool '+name+' exists already'); this.tools[name]=def||{}; return def}
 can(to){ return to===this.state||STEPS[this.state].includes(to)}
 to(state,tool){ const from=this.state, was=this.tool; if(tool!==undefined) this.tool=tool; if(from===state&&was===this.tool) return false; if(!STEPS[state]) throw new Error('unknown state '+state);
  if(!this.can(state)&&from!==state){ this.state='Idle'; this.emit('state',{from,to:'Idle',tool:was,forced:true})}   // never stuck: an unexpected step goes through Idle
  const f=this.state; this.state=state; this.emit('state',{from:f,to:state,tool:this.tool}); return true} }

// ---------------------------------------------------------------- geometry (the same rules as core/geom_ops.py)
const hyp=Math.hypot;
function arcOf(a,b,k){ const L=hyp(b[0]-a[0],b[1]-a[1]); if(Math.abs(k)<1e-9||L<1e-9) return null; const r=L*(1+k*k)/(4*Math.abs(k)),h=L/2*(1-k*k)/(2*k),nx=-(b[1]-a[1])/L,ny=(b[0]-a[0])/L,cx=(a[0]+b[0])/2+nx*h,cy=(a[1]+b[1])/2+ny*h; return {cx,cy,r,t0:Math.atan2(a[1]-cy,a[0]-cx),sw:4*Math.atan(k)}}
function side(a,b,k,tol){ const c=arcOf(a,b,k||0); if(!c) return [[b[0],b[1]]]; const e=Math.min(tol||.002,c.r*.1),n=Math.max(2,Math.min(180,Math.ceil(Math.abs(c.sw)/(2*Math.acos(Math.max(-1,1-e/c.r)))))),o=[]; for(let i=1;i<n;i++) o.push([c.cx+c.r*Math.cos(c.t0+c.sw*i/n),c.cy+c.r*Math.sin(c.t0+c.sw*i/n)]); o.push([b[0],b[1]]); return o}
function flatten(C,closed,tol){ if(!C.length) return []; const o=[[C[0][0],C[0][1]]],n=C.length; for(let i=0;i<(closed?n:n-1);i++) o.push(...side(C[i],C[(i+1)%n],C[i][2],tol)); if(closed&&o.length>1) o.pop(); return o}
function bulge3(a,b,m){ const ax=a[0]-m[0],ay=a[1]-m[1],bx=b[0]-m[0],by=b[1]-m[1],g=Math.atan2(ax*by-ay*bx,ax*bx+ay*by); if(Math.abs(Math.abs(g)-Math.PI)<1e-9||Math.abs(g)<1e-12) return 0; const k=Math.tan((2*Math.PI-2*Math.abs(g))/4); return g>0?-k:k}
function bulgeT(d,a,b){ const cx=b[0]-a[0],cy=b[1]-a[1],t=Math.atan2(d[0]*cy-d[1]*cx,d[0]*cx+d[1]*cy); return Math.abs(t)>1e-9?Math.tan(Math.max(-3.1,Math.min(3.1,t))/2):0}
function endDir(C){ const a=C[C.length-2],b=C[C.length-1],t=2*Math.atan(a[2]||0),dx=b[0]-a[0],dy=b[1]-a[1],L=hyp(dx,dy)||1; return [(dx*Math.cos(t)-dy*Math.sin(t))/L,(dx*Math.sin(t)+dy*Math.cos(t))/L]}
function reverse(C,closed){ const n=C.length,o=[]; for(let k=0;k<n;k++){ const i=n-1-k,p=i>0?C[i-1]:closed?C[n-1]:null; o.push([C[i][0],C[i][1],p&&p[2]?-p[2]:0])} return o}
const area=P=>{let a=0;for(let i=0,j=P.length-1;i<P.length;j=i++)a+=P[j][0]*P[i][1]-P[i][0]*P[j][1];return a/2};
const pip=(x,y,p)=>{let c=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const [xi,yi]=p[i],[xj,yj]=p[j];if((yi>y)!==(yj>y)&&x<(xj-xi)*(y-yi)/((yj-yi)||1e-12)+xi)c=!c}return c};
const orient=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
const segX=(a,b,c,d)=>orient(a,b,c)*orient(a,b,d)<=0&&orient(c,d,a)*orient(c,d,b)<=0&&Math.max(a[0],b[0])>=Math.min(c[0],d[0])&&Math.max(c[0],d[0])>=Math.min(a[0],b[0])&&Math.max(a[1],b[1])>=Math.min(c[1],d[1])&&Math.max(c[1],d[1])>=Math.min(a[1],b[1]);
const linesX=(P,pc,Q,qc)=>{ const n=pc?P.length:P.length-1,m=qc?Q.length:Q.length-1; for(let i=0;i<n;i++) for(let j=0;j<m;j++) if(segX(P[i],P[(i+1)%P.length],Q[j],Q[(j+1)%Q.length])) return true; return false};
// is the shape F (ring or open line) selected by the ring R? touch = crossing selection, else it must be inside
function selects(F,closed,R,touch){ if(!F.length) return false; const all=F.every(p=>pip(p[0],p[1],R)), x=linesX(F,closed,R,true); return touch?x||F.some(p=>pip(p[0],p[1],R))||closed&&F.length>2&&pip(R[0][0],R[0][1],F):all&&!x}
function lineX(a,b,c,d){ const r=[b[0]-a[0],b[1]-a[1]],s=[d[0]-c[0],d[1]-c[1]],den=r[0]*s[1]-r[1]*s[0]; if(Math.abs(den)<1e-12) return null; const t=((c[0]-a[0])*s[1]-(c[1]-a[1])*s[0])/den,u=((c[0]-a[0])*r[1]-(c[1]-a[1])*r[0])/den; return t>=-1e-9&&t<=1+1e-9&&u>=-1e-9&&u<=1+1e-9?[a[0]+t*r[0],a[1]+t*r[1]]:null}
// touch points of the tangents from p to a circle
function tangents(p,c){ const dx=p[0]-c[0],dy=p[1]-c[1],d=hyp(dx,dy); if(d<=c[2]*(1+1e-9)) return []; const g=Math.atan2(dy,dx),h=Math.acos(c[2]/d); return [g+h,g-h].map(t=>[c[0]+c[2]*Math.cos(t),c[1]+c[2]*Math.sin(t)])}
const geo={arcOf,side,flatten,bulge3,bulgeT,endDir,reverse,area,pip,segX,linesX,selects,lineX,tangents};

// ---------------------------------------------------------------- the smart polyline while it is drawn
// ctrl = [[x,y,bulge of the side after it]]; how: 'tangent' | '3p' | 'bulge'
class PathDraft{
 constructor(){ this.ctrl=[]; this.arc=false; this.how='tangent'; this.k=.4142; this.mid=null}
 get length(){ return this.ctrl.length}
 mode(m){ if(m==='line'){this.arc=false} else { if(!this.ctrl.length) return false; this.arc=true; if(m!=='arc') this.how=m} this.mid=null; return true}
 bulge(p){ const C=this.ctrl,a=C[C.length-1]; if(!this.arc||!a) return 0; if(this.how==='3p') return this.mid?bulge3(a,p,this.mid):0; if(this.how==='bulge') return this.k; return C.length>1?bulgeT(endDir(C),a,p):this.k}
 add(p){ const C=this.ctrl,a=C[C.length-1]; if(a&&hyp(a[0]-p[0],a[1]-p[1])<1e-6) return false; if(this.arc&&a&&this.how==='3p'&&!this.mid){ this.mid=[p[0],p[1]]; return 'mid'} if(a) a[2]=this.bulge(p); C.push([p[0],p[1],0]); this.mid=null; return true}
 back(){ if(this.mid){this.mid=null; return true} if(!this.ctrl.length) return false; this.ctrl.pop(); if(this.ctrl.length) this.ctrl[this.ctrl.length-1][2]=0; else this.arc=false; return true}
 // the path with the cursor as its next point
 preview(p){ if(!p||!this.ctrl.length) return this.ctrl.map(q=>q.slice()); const C=this.ctrl.map(q=>q.slice()),a=C[C.length-1]; if(hyp(a[0]-p[0],a[1]-p[1])<1e-9) return C; a[2]=this.bulge(p); C.push([p[0],p[1],0]); return C}
 close(){ const C=this.ctrl; if(C.length<3&&!(C.length===2&&(this.arc||C[0][2]))) return null; const o=C.map(q=>q.slice()); if(this.arc) o[o.length-1][2]=this.bulge(C[0]); return o} }

// ---------------------------------------------------------------- numbers: the rules of core/numbers.py (a test compares both)
const UNITF={mm:.001,cm:.01,dm:.1,m:1,in:.0254,'"':.0254,ft:.3048,"'":.3048,yd:.9144,'مم':.001,'سم':.01,'م':1};
const norm=t=>String(t).replace(/[٠-٩]/g,c=>c.charCodeAt(0)-0x660).replace(/[۰-۹]/g,c=>c.charCodeAt(0)-0x6F0).replace(/٫/g,'.').replace(/٬/g,'').replace(/[−–]/g,'-').replace(/[”“″]/g,'"').replace(/[’‘′]/g,"'").trim();
function toNum(t){ t=norm(t).replace(/\s/g,''); if(/[.,]{2}/.test(t)||!/^[+\-]?[\d.,]*\d[\d.,]*$/.test(t)) return NaN; const c=(t.match(/,/g)||[]).length,d=(t.match(/\./g)||[]).length;
 if(c&&d) t=t.lastIndexOf('.')>t.lastIndexOf(',')?t.replace(/,/g,''):t.replace(/\./g,'').replace(',','.'); else if(c>1) t=t.replace(/,/g,''); else if(d>1) t=t.replace(/\./g,''); else t=t.replace(',','.'); return +t}
const TOK=/\s*(?:(\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*|[.,]\d+)\s*(mm|cm|dm|ft|in|yd|m|مم|سم|م|"|')?|([-+*\/×÷()]))/y;
// [value, 1 = metres | 0 = plain number] or null
function calc(t){ const T=[]; TOK.lastIndex=0; while(TOK.lastIndex<t.length){ const at=TOK.lastIndex,m=TOK.exec(t); if(!m){ if(!t.slice(at).trim()) break; return null} T.push(m[3]?{'×':'*','÷':'/'}[m[3]]||m[3]:[toNum(m[1])*(m[2]?UNITF[m[2]]:1),m[2]?1:0])} if(!T.length||T.length>60) return null; let k=0; const bad=()=>{throw 0};
 const factor=()=>{ const q=T[k++]; if(Array.isArray(q)) return q; if(q==='+'||q==='-'){ const v=factor(); return [q==='-'?-v[0]:v[0],v[1]]} if(q==='('){ const r=sum(); if(T[k++]!==')') bad(); return r} return bad()};
 const term=()=>{ let [v,d]=factor(); while(T[k]==='*'||T[k]==='/'){ const o=T[k++],[w,e]=factor(); if(o==='*'){ if(d&&e) bad(); v*=w; d=d||e} else { if(!w||e&&!d) bad(); v/=w; d-=e} } return [v,d]};
 const sum=()=>{ let [v,d]=term(); while(T[k]==='+'||T[k]==='-'){ const o=T[k++],[w,e]=term(); if(d!==e) d=1; v=o==='+'?v+w:v-w} return [v,d]};
 try{ const r=sum(); return k===T.length?r:null}catch(e){ if(e!==0) throw e; return null} }
function len(t){ t=norm(t).toLowerCase(); let m=t.match(/^([+\-]?\d+(?:[.,]\d+)?)\s*(?:'|ft)\s*[- ]?\s*(\d+(?:[.,]\d+)?)\s*(?:"|in)?$/);
 if(m){ const f=toNum(m[1]); return (Math.abs(f)*.3048+toNum(m[2])*.0254)*(t[0]==='-'?-1:1)}
 m=t.match(/^([+\-]?[\d.,\s]*\d[\d.,]*|[+\-]?[.,]\d+)\s*(mm|cm|dm|ft|in|yd|m|مم|سم|م|"|')?$/); if(m){ const v=toNum(m[1])*UNITF[m[2]||'m']; if(!isNaN(v)) return v}
 m=t.match(/^([+\-]?)(?:(\d+)[- ])?(\d+)\/(\d+)\s*(?:"|in)$/); if(m&&+m[4]) return (m[1]==='-'?-1:1)*(+(m[2]||0)+m[3]/m[4])*.0254; const r=calc(t); return r?r[0]:NaN}
function plain(t){ const r=calc(norm(t).toLowerCase()); return r&&!r[1]?r[0]:NaN}
return {Emitter,CommandStack,ToolMachine,PathDraft,STEPS,geo,num:{UNITF,norm,toNum,len,plain}};
})();
if(typeof module!=='undefined') module.exports=FGCore;
"""
