# JavaScript of the unified app (core + components + workspaces). Assembled into app_page.APP_PAGE.
from .app_3d import VIEW3D_JS
from .app_flow import FLOW_JS
from .app_layout import LAYOUT_JS
from .app_study import STUDY_JS
from .app_ws import WS_JS

CORE_JS = r"""
'use strict';
const $=id=>document.getElementById(id);
const DPR=()=>window.devicePixelRatio||1;
let LANG=localStorage.getItem('fg_lang')||'ar', THEME=localStorage.getItem('fg_theme')||'dark'; window.addEventListener('storage',e=>{ if(e.key==='fg_theme'){ THEME=e.newValue||'dark'; document.documentElement.dataset.theme=THEME; render()} });
const L=(en,ar)=>LANG==='ar'&&ar?ar:en;
const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(v,n=2)=>v==null||v===''||isNaN(v)?'-':(+v).toFixed(n);
const pct=v=>v==null||v===''||isNaN(v)?'-':'\u2066'+(100*v).toFixed(1)+' %\u2069';
const phL=ph=>ph?(LANG==='ar'&&REF.phase_ar&&REF.phase_ar[ph]?REF.phase_ar[ph].split(' (')[0]:ph.replace('_',' ')):'';
const uid=()=>Math.random().toString(16).slice(2,10);
const GRADE_COL={'A*':'#9b1c1c','A':'#c2410c','B':'#a16207','C':'#237a35','N/A':'#868e96'};
const VERD_COL={PASS:'#2b8a3e',MARGINAL:'#e67700',FAIL:'#d6336c'};
const VERD_AR={PASS:'مقبول',MARGINAL:'حدّي',FAIL:'غير مقبول'};
const HZ=['fire','gas'], HZ_L={fire:['Fire','حريق'],gas:['Flammable gas','غاز قابل للاشتعال'],toxic:['Toxic gas','غاز سام']};
const hzL=h=>L(...HZ_L[h]);
// toxic gas is part of the study when the engineer says so, or when nothing was said and the study holds something toxic
function toxOn(){ const t=P&&P.philosophy.toxic_gas; return !P?false:t!=null?!!t:P.equipment.concat(P.streams||[]).some(e=>e.h2s_ppm>0)||P.zones.some(z=>z.hazards==='toxic')||P.detectors.some(d=>d.kind==='toxic')}
function syncHz(){ const t=toxOn(); if(t!==HZ.includes('toxic')){ if(t) HZ.push('toxic'); else HZ.length=2} }
let P=null, D={}, REF={}, PATH='', DIRTY=false, WS='home', UNDO=[], REDO=[], saveT=null, inflight=null;

// ---------------------------------------------------------------- i18n / theme
function applyLang(){ document.documentElement.lang=LANG; document.documentElement.dir=LANG==='ar'?'rtl':'ltr'; $('langlbl').textContent=LANG==='ar'?'EN':'ع';
  document.querySelectorAll('[data-t]').forEach(e=>{const [en,ar]=e.dataset.t.split('|');e.textContent=L(en,ar)}); render()}
function toggleLang(){ LANG=LANG==='ar'?'en':'ar'; try{localStorage.setItem('fg_lang',LANG)}catch(e){} applyLang()}
function toggleTheme(){ THEME=THEME==='dark'?'light':'dark'; try{localStorage.setItem('fg_theme',THEME)}catch(e){} document.documentElement.dataset.theme=THEME; render()}
function css(v){return getComputedStyle(document.documentElement).getPropertyValue(v).trim()}

// ---------------------------------------------------------------- server
let busyN=0; function busy(on){busyN+=on?1:-1;$('busy').style.display=busyN>0?'block':'none'}
async function api(path,body,quiet){ busy(true); try{ const r=await fetch(path,body===undefined?{}:{method:'POST',body:JSON.stringify(body)});
    const j=await r.json(); if(!r.ok||j.error){ if(!quiet) { if(j.trace) console.warn(j.trace); toast(LANG==='ar'&&j.error_ar||j.error||'Error','err')}; throw j} return j } finally{busy(false)} }
function toast(t,kind){ const e=document.createElement('div'); e.className='toast '+(kind||''); e.textContent=t; const h=$('toasts'); while(h.querySelectorAll('.toast:not(.ask):not(.err):not(.busy)').length>1) h.querySelector('.toast:not(.ask):not(.err):not(.busy)').remove(); h.appendChild(e); if(kind!=='busy') setTimeout(()=>e.remove(),kind==='err'?9000:3200); return e}
// a step that can take minutes (a very large drawing): how far it is, and Cancel
async function longApi(path,body,label){ const e=toast(label,'busy'); e.classList.add('ask'); e.innerHTML=`<div class="lt"></div><div class="askb"><button>${L('Cancel','إلغاء')}</button></div>`; const w=e.querySelector('.lt'), b=e.querySelector('button'); w.textContent=label; b.hidden=true;
  b.onclick=()=>{ b.disabled=true; fetch('/api/cancel',{method:'POST',body:'{}'}).catch(()=>{})};
  const t=setInterval(async()=>{ try{ const j=await (await fetch('/api/progress')).json(); if(j.can_stop) w.textContent=label+' '+j.pct+'%'; b.hidden=!j.can_stop}catch(x){} },400);
  try{ return await api(path,body)} finally{ clearInterval(t); e.remove()} }
function setStudy(j){ if(j.project){P=j.project; ZSIG=zoneSig()} if(j.derived) D=j.derived; if(j.refs) REF=j.refs; if('path' in j) PATH=j.path; if('dirty' in j) DIRTY=j.dirty; header()}
function header(){ syncHz(); $('ptitle').textContent=(P&&P.info.name)||'F&G Mapping Suite'; $('ppath').textContent=PATH||L('not saved yet','لم يُحفظ بعد');
  const st=$('stale'); if(st) st.style.display=D&&D.drawing&&D.drawing.results_stale?'':'none';
  buildRail(); stepBar(); const s=$('saved'); s.className=DIRTY?'dirty':''; s.textContent=DIRTY?L('● Unsaved','● غير محفوظ'):L('✓ Saved','✓ محفوظ'); document.title=(DIRTY?'• ':'')+((P&&P.info.name)||'F&G Mapping Suite')}

// ---------------------------------------------------------------- undo + sync (the page owns the project)
const snap=()=>JSON.stringify(P);
// while a mouse button is down an object of the study may be held: it is not replaced under the hand
let PRESSED=null; const LATE=new Map(); for(const [e,v] of [['mousedown',1],['mouseup',0],['blur',0]]) window.addEventListener(e,q=>{ if(e==='blur'&&q.target!==window) return; PRESSED=v?q.target:null; if(!v&&LATE.size) setTimeout(()=>{ const l=[...LATE.values()]; LATE.clear(); l.forEach(f=>f())},0)},true);
// a panel is not rebuilt between the press and the release of a button in it: the click would be lost (a field that is left by that press saves first)
function later(host,fn){ if(PRESSED&&PRESSED.nodeType&&host.contains(PRESSED)&&PRESSED.closest('button,a,summary,label,.ci,.next')){ LATE.set(host,fn); return true} LATE.delete(host); return false}
function setHtml(host,html){ if(!host||later(host,()=>setHtml(host,html))||host._html===html) return; host._html=html; host.innerHTML=html}
function mark(){ UNDO.push(snap()); if(UNDO.length>150) UNDO.shift(); REDO=[]}
function commit(opts){ opts=opts||{}; DIRTY=true; rehome(); header(); clearTimeout(saveT); saveT=setTimeout(push,opts.now?0:350); if(opts.render!==false) refresh()}
// one at a time and in order: an older project must never arrive after a newer one
let PUSHING=null; async function push(){ clearTimeout(saveT); saveT=null; while(PUSHING) await PUSHING; clearTimeout(saveT); saveT=null; PUSHING=pushNow(); try{ await PUSHING}finally{ PUSHING=null} }
let UNDONE=false; async function pushNow(){ const body={project:P,undone:UNDONE}, sent=JSON.stringify(P); UNDONE=false; try{ const j=await api('/study/project',body,true); D=j.derived; if(j.patched&&!PRESSED&&JSON.stringify(P)===sent) P=j.project; if(!document.activeElement||!document.activeElement.closest('table')) refresh(); else refreshDerived(); needCov()}catch(e){ toast(L('Could not apply the change: ','تعذر تطبيق التعديل: ')+(e.error||e),'err')} }
// in the step "Drawing" the buttons above belong to the drawing
function drwUndo(k){ if(WS!=='draw') return false; try{ const w=drwWin(); if(w&&w.eval('S&&S.open')){ w[k](); return true} }catch(e){} return false}
function undo(){ if(drwUndo('undo')) return; if(!UNDO.length) return toast(L('Nothing to undo','لا يوجد ما يمكن التراجع عنه')); REDO.push(snap()); UNDONE=true; P=JSON.parse(UNDO.pop()); ZSIG=zoneSig(); commit({now:true}); render()}
function redo(){ if(drwUndo('redo')) return; if(!REDO.length) return; UNDO.push(snap()); UNDONE=true; P=JSON.parse(REDO.pop()); ZSIG=zoneSig(); commit({now:true}); render()}

// ---------------------------------------------------------------- questions: a card in the corner, the page stays usable
let ASK=null; function ask(text,yes,no,input){ if(ASK) ASK(null); return new Promise(res=>{ const e=document.createElement('div'); e.className='toast ask'; e.setAttribute('role','alertdialog'); const t=document.createElement('div'); t.textContent=text; e.appendChild(t); let i=null; if(input!==undefined){ i=document.createElement('input'); i.type='text'; i.dir='ltr'; i.value=input; e.appendChild(i)}
  const r=document.createElement('div'); r.className='askb'; const done=v=>{ ASK=null; e.remove(); document.removeEventListener('keydown',key,true); res(v)}, key=q=>{ if(q.key==='Escape'){ q.preventDefault(); q.stopPropagation(); done(null)} if(q.key==='Enter'&&i&&document.activeElement===i){ q.preventDefault(); done(i.value.trim())} }; ASK=done;
  for(const [n,v] of [[yes,1],[no,0]]){ const b=document.createElement('button'); b.className='btn sm'+(v?' pri':''); b.textContent=n; b.onclick=()=>done(i?(v?i.value.trim():null):!!v); r.appendChild(b)} e.appendChild(r); $('toasts').appendChild(e); document.addEventListener('keydown',key,true); (i||r.firstChild).focus()})}

// ---------------------------------------------------------------- files
const sure=(t,yes)=>modal(esc(t),`<p>${L('What was not saved is lost.','اللي ما اتحفظش هيضيع.')} ${esc((P&&P.info.name)||'')}</p>`,[[L('Keep the present study','خلي الدراسة الحالية'),null],[yes,true,'pri']]);
// another study is on the table: its own drawing, or none
async function otherStudy(path,body){ await flushDrawing().catch(()=>{}); const j=await api(path,body||{}); if(j.cancelled) return null; UNDO=[]; REDO=[]; SKIP.clear(); CADBG=null; const f=$('drawframe'); if(f) f.remove(); if(WSX.draw) WSX.draw.built=null; setStudy(j); invalidate(); go('home'); if(D.drawing&&D.drawing.missing) toast(L('The drawing of this study is not in its place any more. Open it again in the step "Drawing": ','رسمة الدراسة مش في مكانها. افتحها تاني من خطوة "الرسمة": ')+D.drawing.missing,'err'); if(P.detectors.length) needCov(); cadBackground().then(()=>{ if(WSX[WS]&&WSX[WS].V) WSX[WS].V.paint()}); return j}
async function newStudy(){ if(DIRTY&&!await sure(L('Discard the unsaved changes?','تجاهل التعديلات غير المحفوظة؟'),L('Discard','تجاهل'))) return; await otherStudy('/study/new')}
async function demoStudy(){ if(DIRTY&&!await sure(L('Discard the unsaved changes?','تجاهل التعديلات غير المحفوظة؟'),L('Discard','تجاهل'))) return; await otherStudy('/study/demo'); toast(L('Demo study loaded','تم تحميل مثال'))}
async function openStudy(){ if(DIRTY&&!await sure(L('Discard the unsaved changes?','تجاهل التعديلات غير المحفوظة؟'),L('Discard','تجاهل'))) return;
  if(REF.native_dialogs){ const j=await otherStudy('/study/open'); if(!j) return; return toast(L('Opened ','تم فتح ')+PATH,'ok')}
  $('fileup').click()}
$('fileup').addEventListener('change',async e=>{ const f=e.target.files[0]; if(!f) return; const txt=await f.text(); e.target.value='';
  try{ let pj; try{ pj=JSON.parse(txt); if(!pj||typeof pj!=='object'||Array.isArray(pj)) throw 0}catch(x){ return toast(L('This file is damaged or is not an F&G study. The open study stays as it is; the last automatic copy is _autosave.fgs in the work folder.','الملف تالف أو مش ملف دراسة. الدراسة المفتوحة زي ما هي، وآخر نسخة تلقائية اسمها ‎_autosave.fgs في فولدر الشغل.'),'err')} await otherStudy('/study/upload',{project:pj}); toast(L('Opened ','تم فتح ')+f.name,'ok')}catch(err){toast(L('Not a study file','الملف ليس ملف دراسة'),'err')}});
async function saveStudy(as){ if(WS==='draw') await syncDrawing(true); await push(); let j=await api('/study/save',{as:!!as}); if(j.exists){ if(!await sure(L('Another study has this name. Replace it?','فيه دراسة تانية بنفس الاسم. تستبدلها؟')+' '+j.exists,L('Replace','استبدال'))) return toast(L('Not saved. Give the project another name and save again.','ما اتحفظش. غيّر اسم المشروع واحفظ تاني.'),'err'); j=await api('/study/save',{path:j.exists,overwrite:true})} if(j.cancelled) return; setStudy(j); toast(L('Saved: ','تم الحفظ: ')+j.saved,'ok')}
async function quitApp(){ if(DIRTY){ const a=await ask(L('Save the study before closing?','حفظ الدراسة قبل الإغلاق؟'),L('Save','حفظ'),L('Close without saving','إغلاق بدون حفظ')); if(a===null) return; if(a) await saveStudy()}
  try{ await push()}catch(e){} try{ await fetch('/api/shutdown',{method:'POST',body:'{}'})}catch(e){} $('closed').style.display='flex'; HB&&clearInterval(HB)}
window.addEventListener('beforeunload',e=>{ if(DIRTY){e.preventDefault();e.returnValue=''} });
async function pick(kind,title,filters,initial){ const j=await api('/study/pick',{kind,title,filters,initial}); if(!j.native){ return await ask(title+L(' (full path)',' (المسار كامل)'),L('OK','موافق'),L('Cancel','إلغاء'),initial||'')||''} return j.path||''}
// where a file goes: the folder dialog, starting at the last one; null = cancelled. Without a dialog: the usual folder.
async function askOut(title){ if(!REF.folder_dialog) return {}; const j=await api('/study/pick',{kind:'folder',title:title||L('Choose the folder for the file','اختار الفولدر اللي الملف هيتحفظ فيه')}); return !j.native?{}:j.path?{dir:j.path}:null}
function fileLink(f){ return `<div class="row" style="margin:4px 0"><span class="ltr hint" style="flex:1;overflow:hidden;text-overflow:ellipsis">${esc(f)}</span><button class="btn sm" onclick="openFile('${encodeURIComponent(f)}')">${L('Open','فتح')}</button><a class="btn sm" href="/api/file?path=${encodeURIComponent(f)}" download>${L('Download','تنزيل')}</a></div>`}
// a DWG beside a DXF that was just written, when AutoCAD or the ODA File Converter is on this PC
async function dwgToo(f,id,asked){ try{ if(!asked&&localStorage.getItem('fg_dwg')==='0') return}catch(e){} try{ const q=await (await fetch('/api/dwg')).json(), h=$(id); if(!h) return; h.querySelectorAll('[data-dwg]').forEach(e=>e.remove());
  if(!q.by&&!asked) return h.insertAdjacentHTML('beforeend',q.ask?`<div data-dwg><button class="btn sm" onclick="dwgToo(decodeURIComponent('${encodeURIComponent(f).replace(/'/g,'%27')}'),'${id}',true)">${L('Make a DWG with AutoCAD','اعمل DWG بالـ AutoCAD')}</button></div>`:`<div class="hint" data-dwg>${L('A DWG too: install AutoCAD or the free ODA File Converter on this PC.','عايز DWG كمان: لازم AutoCAD أو ODA File Converter (مجاني) يكون على الجهاز.')}</div>`);
  h.insertAdjacentHTML('beforeend',`<div class="hint" data-dwg>${L('Making the DWG …','بيجهّز ملف DWG …')}</div>`); const r=await (await fetch('/api/dwg',{method:'POST',body:JSON.stringify({files:[f],asked:!!asked})})).json(), w=$(id)&&$(id).querySelector('[data-dwg]'); if(w) w.outerHTML=(r.files||[]).map(fileLink).join('')+(r.errors||[]).map(x=>`<div class="note w"><span>${esc(L(x.en,x.ar))}</span></div>`).join('')}catch(e){} }
async function openFile(f){ const j=await api('/study/open_path',{path:decodeURIComponent(f)}); if(!j.opened) window.open('/api/file?path='+f,'_blank')}

// ---------------------------------------------------------------- modal / palette
function modal(title,html,buttons,wide){ const v=$('veil'); v.innerHTML=`<div class="modal ${wide?'wide':''}"><header>${title}</header><div class="mb">${html}</div><footer></footer></div>`;
  const f=v.querySelector('footer'); return new Promise(res=>{ for(const [t,val,cls] of (buttons||[[L('Close','إغلاق'),null]])){ const b=document.createElement('button'); b.className='btn '+(cls||''); b.textContent=t; b.onclick=()=>{ const r=typeof val==='function'?val():val; if(r===false) return; close(); res(r)}; f.appendChild(b)}
    const close=()=>{v.classList.remove('on');v.innerHTML='';document.removeEventListener('keydown',kd)}; const kd=e=>{if(e.key==='Escape'){close();res(null)}}; document.addEventListener('keydown',kd); v.classList.add('on'); v.onclick=e=>{if(e.target===v){close();res(null)}};
    const fi=v.querySelector('input,select'); if(fi) setTimeout(()=>fi.type!=='range'&&!v.contains(document.activeElement)&&fi.focus(),30)})}
function commands(){ const c=WSDEF.map(w=>[L('Go to: ','اذهب إلى: ')+L(w.en,w.ar),()=>go(w.id),w.key||'']);
  return c.concat([[L('Save','حفظ'),()=>saveStudy(),'Ctrl+S'],[L('Save as…','حفظ باسم…'),()=>saveStudy(true),''],[L('New study','دراسة جديدة'),newStudy,''],[L('Open study…','فتح دراسة…'),openStudy,'Ctrl+O'],[L('Load the demo study','تحميل مثال'),demoStudy,''],
   [L('Calculate coverage','احسب التغطية'),()=>{go('layout');calcCov()},''],[L('Place the detectors automatically','وزّع الكواشف تلقائياً'),()=>{go('layout');autoLayout()},'','توزيع كاشف detector auto layout'],[L('Optimise one zone…','تحسين منطقة واحدة…'),()=>{go('layout');optimiseDlg()},''],[L('Add zone','إضافة منطقة'),()=>{go('plant');WSX.plant.setTool('zone')},''],[L('Add equipment','إضافة معدة'),()=>{go('plant');WSX.plant.setTool('equipment')},'','add معدات'],
   [L('Copy the drawing model into the study','نقل موديل الرسمة للدراسة'),()=>fromDrawing(),''],[L('Auto study from the drawing','دراسة تلقائية من الرسمة'),()=>autoCadDlg(),''],
   [L('Export Detect3D hand-over (xlsx)','تصدير ملف Detect3D'),()=>d3dExport('handover'),''],[L('Import Detect3D results','استيراد نتائج Detect3D'),()=>{go('d3d');d3dScan()},''],
   [L('Word report','تقرير Word'),()=>{go('report');reportWord()},''],[L('Toggle dark / light theme','تبديل المظهر'),toggleTheme,''],[L('العربية / English','العربية / English'),toggleLang,''],[L('Undo','تراجع'),undo,'Ctrl+Z'],[L('Redo','إعادة'),redo,'Ctrl+Y'],
   ...[[L('Gas set points','نقاط الضبط للغاز'),'project','setpoints','alarm action LEL انذار اجراء'],[L('Voting and philosophy','التصويت وفلسفة الكشف'),'project','philosophy','voting 1ooN 2ooN'],[L('Flame detector: model and range','كاشف اللهب: الموديل والمدى'),'project','range','sensitivity حساسية honeywell'],[L('Input documents','المستندات'),'project','inputs','المدخلات documents'],[L('ISA-TR84.00.07 check','مراجعة ISA-TR84.00.07'),'just','isa','compliance مطابقة'],[L('Assumptions','الافتراضات'),'just','assumptions','افتراض assumption'],[L('Engineering decisions','القرارات الهندسية'),'just','decisions','قرار justification مبررات'],[L('Risk reduction and scenarios','تقليل الخطورة والسيناريوهات'),'eff','scen','سيناريو scenario effectiveness فعاليه RRF SIL']].map(([t,ws,at,w])=>[t,()=>jump(ws,at),'',w]),
   [L('Excluded zone (null zone)','منطقة مستثناة (Null zone)'),()=>{go('layout');WSX.layout.setTool('null')},'','dead ميته'],[L('Place a detector by hand','ضع كاشف بإيدك'),()=>{go('layout');WSX.layout.setTool('place')},'','add detector اضف كواشف'],[L('Register of detectors and leak sources (xlsx)','سجل الكواشف ومصادر التسريب (xlsx)'),()=>{go('report');reportReg()},'','list table جدول'],[L('Detector layout drawing (DXF)','لوحة توزيع الكواشف (DXF)'),()=>{go('report');reportDwg()},'','dwg رسمه'],[L('3D layout drawing (DXF)','رسمة التوزيع 3D (DXF)'),()=>{go('report');report3d()},'','dwg 3d رسمه سبورت fov'],[L('Company report template','قالب تقرير الشركة'),()=>{go('report');tplPick()},'','word template docx'],[L('Detector models and fluids of your own','موديلات ومواد من عندك'),()=>jump('project','own'),'','library مكتبه'] ])}
// Arabic letters that people type in more than one way
const norm=s=>String(s).toLowerCase().replace(/[\u064b-\u065f\u0670\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/ى/g,'ي');
function palette(){ const v=$('veil'); v.innerHTML=`<div id="pal"><input id="palq" placeholder="${L('Type a command or a workspace…','اكتب أمر أو اسم مساحة عمل…')}"><div class="items" id="palit"></div></div>`; v.classList.add('on');
  let sel=0, list=[]; const cur=LANG; LANG='en'; const en=commands(); LANG='ar'; const ar=commands(); LANG=cur; const all=commands().map((c,i)=>[...c,norm(en[i][0]+' '+ar[i][0]+' '+(c[3]||''))]); const draw=()=>{ const q=norm($('palq').value).trim(); list=all.filter(c=>!q||q.split(/\s+/).every(w=>c[c.length-1].includes(w))); sel=Math.min(sel,Math.max(list.length-1,0));
    $('palit').innerHTML=list.map((c,i)=>`<div class="it ${i===sel?'on':''}" data-i="${i}">${esc(c[0])}<small>${c[2]?'<kbd>'+c[2]+'</kbd>':''}</small></div>`).join('')||'<div class="it hint">-</div>'};
  const close=()=>{v.classList.remove('on');v.innerHTML=''}; const run=i=>{const c=list[i];close();if(c)c[1]()};
  draw(); $('palq').focus(); $('palq').oninput=()=>{sel=0;draw()}; $('palit').onclick=e=>{const it=e.target.closest('.it');if(it)run(+it.dataset.i)};
  $('palq').onkeydown=e=>{ if(e.key==='ArrowDown'){sel=Math.min(sel+1,list.length-1);draw();e.preventDefault()} else if(e.key==='ArrowUp'){sel=Math.max(sel-1,0);draw();e.preventDefault()} else if(e.key==='Enter') run(sel); else if(e.key==='Escape') close()};
  v.onclick=e=>{if(e.target===v)close()}}
document.addEventListener('keydown',e=>{ const k=e.key.toLowerCase(), inField=e.target.closest&&e.target.closest('input:not([type=checkbox]):not([type=range]),select,textarea');
  if((e.ctrlKey||e.metaKey)&&k==='k'){e.preventDefault();return palette()}
  if((e.ctrlKey||e.metaKey)&&k==='s'){e.preventDefault();return saveStudy()}
  if((e.ctrlKey||e.metaKey)&&k==='o'){e.preventDefault();return openStudy()}
  if(inField) return;
  if((e.ctrlKey||e.metaKey)&&k==='z'){e.preventDefault();return undo()}
  if((e.ctrlKey||e.metaKey)&&k==='y'){e.preventDefault();return redo()}
  if(WSKEY[WS]) WSKEY[WS](e)});
const WSKEY={};

// ---------------------------------------------------------------- generic table
// cols: {k,en,ar,t:'text|num|opt|bool|sel|ro|color',o:[options]|fn(row),w,step,fmt,get,set}
function Table(host,cfg){ const T={cfg,sel:new Set(),last:null,q:'',sortK:null,sortD:1};
  T.rows=()=>{ let r=cfg.rows(); if(T.q){const q=T.q.toLowerCase(); r=r.filter(x=>cfg.cols.some(c=>String(c.get?c.get(x):x[c.k]).toLowerCase().includes(q)))}
    if(T.sortK){ const c=cfg.cols.find(c=>c.k===T.sortK); const g=x=>c.get?c.get(x):x[c.k]; r=r.slice().sort((a,b)=>{const A=g(a),B=g(b);return (A>B?1:A<B?-1:0)*T.sortD})} return r};
  T.render=()=>{ const rows=T.rows(); const key=cfg.key||'id';
    const opts=(c,r)=>{ const o=typeof c.o==='function'?c.o(r):c.o; return o.map(x=>Array.isArray(x)?x:[x,x])};
    const cell=(c,r)=>{ const v=c.get?c.get(r):r[c.k]; const a=`data-k="${c.k}"`;
      if(c.t==='ro') return `<td class="ro">${c.fmt?c.fmt(v,r):esc(v)}</td>`;
      if(c.t==='bool') return `<td class="c"><input type="checkbox" ${a} ${v?'checked':''}></td>`;
      if(c.t==='num'||c.t==='opt') return `<td><input type="number" step="${c.step||'any'}" ${a} value="${v==null?'':v}" ${c.t==='opt'?'placeholder="auto"':''}></td>`;
      if(c.t==='sel') return `<td><select ${a}>${opts(c,r).map(([val,lb])=>`<option value="${esc(val)}" ${String(val)===String(v)?'selected':''}>${esc(lb)}</option>`).join('')}</select></td>`;
      if(c.t==='color') return `<td><input type="color" ${a} value="${v||'#888888'}"></td>`;
      return `<td><input type="text" ${a} value="${esc(v)}" style="width:${c.w||120}px"></td>`};
    host.innerHTML=`<div class="tbar">${cfg.add!==false?`<button class="btn sm pri" data-act="add">+ ${L('Add','إضافة')}</button>`:''}<button class="btn sm" data-act="dup" ${T.sel.size?'':'disabled'}>${L('Duplicate','تكرار')}</button><button class="btn sm danger" data-act="del" ${T.sel.size?'':'disabled'}>${L('Delete','حذف')}${T.sel.size?' ('+T.sel.size+')':''}</button>${(cfg.extra||'')}<span class="sp"></span><span class="hint">${rows.length} ${L('rows','صف')}</span><input class="q" placeholder="${L('Filter…','تصفية…')}" value="${esc(T.q)}"></div>
     <div class="tw" style="${cfg.h?'max-height:'+cfg.h:''}"><table class="t"><thead><tr><th style="width:28px"><input type="checkbox" data-act="all" ${rows.length&&rows.every(r=>T.sel.has(r[key]))?'checked':''}></th>${cfg.cols.map(c=>`<th data-sort="${c.k}">${L(c.en,c.ar)}${T.sortK===c.k?(T.sortD>0?' ▲':' ▼'):''}</th>`).join('')}</tr></thead>
     <tbody>${rows.map(r=>`<tr data-id="${esc(r[key])}" class="${T.sel.has(r[key])?'sel':''}"><td><input type="checkbox" data-act="sel" ${T.sel.has(r[key])?'checked':''}></td>${cfg.cols.map(c=>cell(c,r)).join('')}</tr>`).join('')||`<tr><td colspan="${cfg.cols.length+1}" class="empty">${cfg.empty||L('Nothing yet','لا يوجد بعد')}</td></tr>`}</tbody></table></div>`;
    const q=host.querySelector('input.q'); q.oninput=()=>{T.q=q.value;const p=q.selectionStart;T.render();const n=host.querySelector('input.q');n.focus();n.setSelectionRange(p,p)}};
  host.addEventListener('click',e=>{ const t=e.target; const act=t.dataset&&t.dataset.act; const key=cfg.key||'id';
    if(act==='add'){ return cfg.onAdd&&cfg.onAdd()} if(act==='del'){ if(!T.sel.size) return; mark(); cfg.onDelete(new Set(T.sel)); T.sel.clear(); commit(); return}
    if(act==='dup'){ mark(); cfg.onDup&&cfg.onDup(new Set(T.sel)); commit(); return}
    if(act==='all'){ const rows=T.rows(); if(t.checked) rows.forEach(r=>T.sel.add(r[key])); else T.sel.clear(); T.render(); cfg.onSelect&&cfg.onSelect(T.sel); return}
    const th=t.closest('th[data-sort]'); if(th){ const k=th.dataset.sort; if(T.sortK===k) T.sortD=-T.sortD; else {T.sortK=k;T.sortD=1} return T.render()}
    const tr=t.closest('tr[data-id]'); if(!tr) return; const id=tr.dataset.id;
    if(act==='sel'||!t.closest('input,select')){ if(act==='sel'){ t.checked?T.sel.add(id):T.sel.delete(id); T.last=id}
      else if(e.shiftKey&&T.last){ const ids=T.rows().map(r=>String(r[key])); const a=ids.indexOf(T.last),b=ids.indexOf(id); for(let i=Math.min(a,b);i<=Math.max(a,b);i++) T.sel.add(ids[i])}
      else{ if(!e.ctrlKey&&!e.metaKey) T.sel.clear(); T.sel.has(id)?T.sel.delete(id):T.sel.add(id); T.last=id}
      T.render(); cfg.onSelect&&cfg.onSelect(T.sel)} });
  host.addEventListener('change',e=>{ const t=e.target; const k=t.dataset&&t.dataset.k; const tr=t.closest('tr[data-id]'); if(!k||!tr) return; const key=cfg.key||'id';
    const r=cfg.rows().find(x=>String(x[key])===tr.dataset.id); const c=cfg.cols.find(c=>c.k===k); if(!r||!c) return; mark();
    let v=c.t==='bool'?t.checked:c.t==='num'?(t.value===''?0:+t.value):c.t==='opt'?(t.value===''?null:+t.value):t.value;
    if(c.t==='sel'&&typeof (c.get?c.get(r):r[c.k])==='number') v=+v;
    const targets=T.sel.has(tr.dataset.id)&&T.sel.size>1&&c.t!=='text'?cfg.rows().filter(x=>T.sel.has(String(x[key]))):[r];
    for(const x of targets){ if(c.set) c.set(x,v); else x[c.k]=v}
    if(targets.length>1) toast(L(`Applied to ${targets.length} selected rows`,`اتطبق على ${targets.length} صف محدد`));
    commit({render:false}); cfg.onChange&&cfg.onChange(r,k)});
  T.select=ids=>{T.sel=new Set(ids);T.render()};
  T.render(); return T}

// ---------------------------------------------------------------- plan view (pan / zoom canvas)
function PlanView(cv,draw){ const V={cx:0,cy:0,k:10,cv,ctx:cv.getContext('2d'),draw};
  V.sx=x=>(x-V.cx)*V.k+cv.width/2; V.sy=y=>cv.height/2-(y-V.cy)*V.k; V.wx=px=>(px-cv.width/2)/V.k+V.cx; V.wy=py=>(cv.height/2-py)/V.k+V.cy;
  V.ev=e=>{const r=cv.getBoundingClientRect();return [V.wx((e.clientX-r.left)*DPR()),V.wy((e.clientY-r.top)*DPR())]};
  V.resize=()=>{const r=cv.parentElement.getBoundingClientRect(); if(!r.width) return; cv.width=r.width*DPR(); cv.height=r.height*DPR(); V.paint()};
  V.paint=()=>{ const c=V.ctx; c.setTransform(1,0,0,1,0,0); c.fillStyle=css('--panel'); c.fillRect(0,0,cv.width,cv.height); V.grid(); draw(V)};
  V.grid=()=>{ const c=V.ctx; let st=1; while(st*V.k<40*DPR()) st*=st===1?5:2; c.strokeStyle=THEME==='dark'?'#1f2630':'#eef1f5'; c.lineWidth=1; c.beginPath();
    for(let x=Math.floor(V.wx(0)/st)*st;x<V.wx(cv.width);x+=st){c.moveTo(V.sx(x),0);c.lineTo(V.sx(x),cv.height)} for(let y=Math.floor(V.wy(cv.height)/st)*st;y<V.wy(0);y+=st){c.moveTo(0,V.sy(y));c.lineTo(cv.width,V.sy(y))} c.stroke();
    c.fillStyle=css('--mute'); c.font=(10*DPR())+'px Segoe UI'; c.fillText(st+' m grid',8*DPR(),cv.height-8*DPR())};
  V.fit=(bb)=>{ if(!bb) return; const [x0,y0,x1,y1]=bb; V.cx=(x0+x1)/2; V.cy=(y0+y1)/2; V.k=Math.min(cv.width/((x1-x0)||10),cv.height/((y1-y0)||10))*0.86; V.paint()};
  V.poly=(pts,close)=>{const c=V.ctx;c.beginPath();pts.forEach((p,i)=>i?c.lineTo(V.sx(p[0]),V.sy(p[1])):c.moveTo(V.sx(p[0]),V.sy(p[1])));if(close)c.closePath()};
  V.rect=(x0,y0,x1,y1)=>V.poly([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],true);
  let pan=null; cv.addEventListener('wheel',e=>{e.preventDefault();const w=V.ev(e),f=e.deltaY<0?1.2:1/1.2;V.k*=f;const w2=V.ev(e);V.cx+=w[0]-w2[0];V.cy+=w[1]-w2[1];V.paint()},{passive:false});
  cv.addEventListener('mousedown',e=>{ if(e.button===1||e.button===2||(e.button===0&&V.panTool&&V.panTool(e))){ pan={x:e.clientX,y:e.clientY,cx:V.cx,cy:V.cy}; cv.style.cursor='grabbing'; e.preventDefault()} });
  window.addEventListener('mousemove',e=>{ if(!pan) return; V.cx=pan.cx-(e.clientX-pan.x)*DPR()/V.k; V.cy=pan.cy+(e.clientY-pan.y)*DPR()/V.k; V.moved=true; V.paint()});
  window.addEventListener('mouseup',()=>{ if(pan){pan=null;cv.style.cursor=''} });
  cv.addEventListener('contextmenu',e=>e.preventDefault());
  new ResizeObserver(()=>V.resize()).observe(cv.parentElement); return V}
let CADBG=null; async function cadBackground(){ try{ const s=await api('/api/state',undefined,true); if(!s.open) return null; const g=await api('/api/geometry',undefined,true); CADBG=g; return g}catch(e){return null} }
function drawCad(V){ if(!CADBG) return; const c=V.ctx; c.strokeStyle=THEME==='dark'?'#3a4452':'#c7ced6'; c.lineWidth=1; c.beginPath();
  for(const [li,f] of CADBG.polys){ c.moveTo(V.sx(f[0]),V.sy(f[1])); for(let i=2;i<f.length;i+=2) c.lineTo(V.sx(f[i]),V.sy(f[i+1]))} c.stroke()}
function projBB(){ const xs=[],ys=[]; for(const z of P.zones){xs.push(z.x0,z.x1);ys.push(z.y0,z.y1)} for(const e of P.equipment){xs.push(e.x,e.x+e.length);ys.push(e.y,e.y+e.width)}
  if(!xs.length&&CADBG&&CADBG.window){ for(const p of CADBG.window){xs.push(p[0]);ys.push(p[1])} } if(!xs.length&&CADBG) for(const [,f] of CADBG.polys) for(let i=0;i<f.length;i+=2){ xs.push(f[i]); ys.push(f[i+1])} if(!xs.length) return [0,0,30,20]; if(xs.length>5000){ const m=a=>a.reduce((p,v)=>[Math.min(p[0],v),Math.max(p[1],v)],[1/0,-1/0]), X=m(xs), Y=m(ys); return [X[0]-2,Y[0]-2,X[1]+2,Y[1]+2]} return [Math.min(...xs)-2,Math.min(...ys)-2,Math.max(...xs)+2,Math.max(...ys)+2]}
function form(obj,fields,onch){ // fields: [k,en,ar,type,opts]
  return fields.map(([k,en,ar,t,o])=>{ const v=obj[k]; const id='f_'+k+'_'+uid();
    if(t==='bool') return `<label class="chk"><input type="checkbox" data-fk="${k}" ${v?'checked':''}> ${L(en,ar)}</label>`;
    let inp; if(t==='sel') inp=`<select data-fk="${k}">${o.map(x=>Array.isArray(x)?x:[x,x]).map(([val,lb])=>`<option value="${esc(val)}" ${String(val)===String(v)?'selected':''}>${esc(lb)}</option>`).join('')}</select>`;
    else if(t==='area') inp=`<textarea data-fk="${k}">${esc(v)}</textarea>`; else if(t==='num') inp=`<input type="number" step="any" data-fk="${k}" value="${v==null?'':v}">`; else inp=`<input type="text" data-fk="${k}" value="${esc(v)}">`;
    return `<label class="f">${L(en,ar)}</label>${inp}`}).join('')}
function bindForm(host,obj,onch){ host.addEventListener('change',e=>{ const k=e.target.dataset.fk; if(!k) return; mark(); const t=e.target;
  obj[k]=t.type==='checkbox'?t.checked:t.type==='number'?(t.value===''?null:+t.value):t.value; commit({render:false}); onch&&onch(k)})}
"""

APP_JS = CORE_JS + WS_JS.replace("/*FLOW*/", FLOW_JS).replace("/*LAYOUT*/", VIEW3D_JS + LAYOUT_JS).replace("/*STUDY*/", STUDY_JS)
