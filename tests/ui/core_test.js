// Pure tests of the page core (no browser): node tests/ui/core_test.js core.js numbers.json
const F=require(process.argv[2]), cases=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8')); let bad=0,n=0;
const ok=(t,c,x)=>{ n++; if(!c){bad++; console.log('FAIL '+t+(x===undefined?'':' '+JSON.stringify(x)))} }, near=(a,b,e)=>Math.abs(a-b)<(e||1e-9), G=F.geo;
// numbers: the same answers as core/numbers.py
for(const [t,v] of cases.length){ const r=F.num.len(t); ok('length '+t,v===null?isNaN(r):near(r,v),[r,v])}
for(const [t,v] of cases.plain){ const r=F.num.plain(t); ok('number '+t,v===null?isNaN(r):near(r,v),[r,v])}
(async()=>{
// command stack
let st='0'; const H=new F.CommandStack(()=>st,s=>{st=s},50), ev=[]; H.on('change',e=>ev.push(e.type)); const done=H.done;
for(let i=1;i<=30;i++){ H.mark('step '+i); st=String(i)} ok('undo label',H.undo()==='step 30'&&st==='29'); while(H.undo()!==null); ok('undo to the start',st==='0'); while(H.redo()!==null); ok('redo to the end',st==='30');
H.undo(); H.mark('new'); st='x'; ok('a new command ends redo',H.redo()===null&&st==='x'); for(let i=0;i<80;i++){ H.mark(''); st='y'+i} ok('limit',H.done.length===50&&H.labels.length===50&&H.done===done);
await H.transact('boom',async()=>{ st='half'; throw new Error('x')}).catch(()=>{}); ok('failure takes everything back',st==='y79'&&H.done.length===50||H.done.length===49&&st==='y79',[st,H.done.length]);
await H.transact('no',()=>{ st='half'; return false}); ok('refused = nothing changed',st==='y79'); H.mark('same'); ok('an empty step is skipped by undo',H.undo()!==null&&st==='y78',st); ok('events',ev.includes('undo')&&ev.includes('redo')&&ev.includes('drop')); H.clear(); ok('clear',H.undo()===null);
// tool machine
const M=new F.ToolMachine(), L=[]; M.on('state',e=>L.push(e.to)); M.to('Armed','line'); M.to('Active'); M.to('Preview'); M.to('Active'); M.to('Armed'); M.to('Idle',null); ok('tool steps',L.join()==='Armed,Active,Preview,Active,Armed,Idle',L); L.length=0; M.to('Active','x'); ok('an unexpected step goes through Idle',M.state==='Active'&&L[0]==='Idle'); M.on('state',()=>{throw 1}); const ce=console.error; console.error=()=>{}; M.to('Idle',null); console.error=ce; ok('a bad listener does not block it',M.state==='Idle'); M.register('a',{}); let e=0; try{M.register('a')}catch(x){e=1} ok('a tool name is unique',e);
// arcs
const C=[[0,0,1],[2,0,0]], P=G.flatten(C,true); ok('half circle area',near(Math.abs(G.area(P)),Math.PI/2,.01),G.area(P)); ok('bulge from 3 points',near(G.bulge3([0,0],[2,0],[1,-1]),1,1e-9),G.bulge3([0,0],[2,0],[1,-1])); ok('tangent arc',near(G.bulgeT([1,0],[0,0],[1,1]),Math.tan(Math.PI/8),1e-9)); ok('end direction',near(G.endDir([[0,0,Math.tan(Math.PI/8)],[1,1,0]])[1],1,1e-9));
const R=G.reverse([[0,0,.5],[2,0,0],[2,2,-.3]],true); ok('reverse twice',JSON.stringify(G.reverse(R,true))===JSON.stringify([[0,0,.5],[2,0,0],[2,2,-.3]]),G.reverse(R,true)); ok('reverse flips the area',near(G.area(G.flatten(R,true)),-G.area(G.flatten([[0,0,.5],[2,0,0],[2,2,-.3]],true)),1e-9));
const T=G.tangents([0,0],[5,0,3]); ok('tangent points',T.length===2&&T.every(p=>near(Math.hypot(p[0],p[1]),4,1e-9)));
// selection rules
const Q=[[1,1],[3,1],[3,3],[1,3]]; ok('window needs all inside',G.selects(Q,true,[[0,0],[4,0],[4,4],[0,4]],false)&&!G.selects(Q,true,[[0,0],[2,0],[2,4],[0,4]],false)); ok('crossing needs a touch',G.selects(Q,true,[[0,0],[2,0],[2,4],[0,4]],true)&&!G.selects(Q,true,[[5,5],[6,5],[6,6],[5,6]],true)); ok('crossing inside a big shape',G.selects(Q,true,[[1.5,1.5],[2,1.5],[2,2],[1.5,2]],true)); ok('open line crossed without a vertex inside',G.selects([[0,2],[4,2]],false,[[1,1],[3,1],[3,3],[1,3]],true));
// smart polyline: line, tangent arc, back, line, close
const D=new F.PathDraft(); ok('no arc before the first point',!D.mode('arc')); D.add([0,0]); D.add([4,0]); D.mode('tangent'); ok('preview has the arc',near(D.preview([5,1])[1][2],Math.tan(Math.PI/8),1e-9)); D.add([5,1]); ok('tangent side',near(D.ctrl[1][2],Math.tan(Math.PI/8),1e-9)); D.mode('line'); D.add([5,4]); D.back(); D.back(); ok('back clears the arc side',D.length===2&&D.ctrl[1][2]===0); D.add([4,3]); D.add([0,3]); ok('close',D.close().length===4); ok('same point refused',D.add([0,3])===false); D.mode('3p'); ok('3 point arc takes the middle first',D.add([-1,1.5])==='mid'&&D.mid); D.back(); ok('back drops the middle point',!D.mid&&D.length===4); while(D.back()); ok('empty',D.length===0&&!D.arc);
console.log(`${n-bad}/${n} checks passed`); process.exit(bad?1:0)})();
