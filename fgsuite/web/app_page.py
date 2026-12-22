# The unified F&G Mapping Suite web app: one window, workspaces on a rail (home, project, plant, drawing, ranking,
# layout & coverage, Detect3D, effectiveness, justification, report). Served by server.py at "/"; the drawing
# workspace embeds the drawing tool ("/draw"). No external files / CDNs - works offline.
from .app_js import APP_JS

APP_HTML = r"""<!DOCTYPE html>
<html lang="ar"><head><meta charset="utf-8"><title>F&G Mapping Suite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#f3f5f8;--panel:#fff;--panel2:#f8fafc;--ink:#18212b;--mute:#667585;--line:#dde3ea;--acc:#e8590c;--acc-s:#fff1e6;
 --pri:#1c64f2;--pri-s:#e8f0fe;--ok:#2b8a3e;--warn:#e67700;--bad:#d6336c;--rail:#111827;--rail-ink:#9aa4b2;--sh:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08);
 --r:10px;--fa:"Segoe UI","Noto Sans Arabic",Tahoma,system-ui,sans-serif}
:root[data-theme=dark]{--bg:#0d1117;--panel:#161b22;--panel2:#1c222b;--ink:#e6edf3;--mute:#8b98a8;--line:#2b333d;--acc-s:#3a2414;--pri-s:#14243f;--rail:#05080d;--sh:0 1px 2px rgba(0,0,0,.4)}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13.5px/1.45 var(--fa);color:var(--ink);background:var(--bg)}
button,input,select,textarea{font:inherit;color:inherit}
#app{display:grid;grid-template-columns:72px 1fr;grid-template-rows:52px 1fr;height:100vh}
#rail{grid-row:1/3;background:var(--rail);display:flex;flex-direction:column;align-items:center;padding:8px 0;gap:2px;z-index:5}
#rail .logo{width:42px;height:42px;border-radius:12px;background:linear-gradient(135deg,#f76707,#d6336c);display:grid;place-items:center;color:#fff;font-weight:800;font-size:15px;margin-bottom:8px;letter-spacing:-.5px}
#rail button{width:60px;border:0;background:none;color:var(--rail-ink);border-radius:10px;padding:7px 0 5px;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:2px;font-size:10.5px;position:relative}
#rail button svg{width:22px;height:22px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
#rail button:hover{background:#1f2937;color:#fff}#rail button.on{background:#1f2937;color:#fff}
#rail button.on::before{content:"";position:absolute;inset-inline-start:-6px;top:10px;bottom:10px;width:3px;border-radius:3px;background:var(--acc)}
#rail .dot{position:absolute;top:5px;inset-inline-end:12px;width:7px;height:7px;border-radius:50%;background:var(--ok)}
#rail .grow{flex:1}
#top{display:flex;align-items:center;gap:8px;padding:0 14px;background:var(--panel);border-bottom:1px solid var(--line);min-width:0}
#top .title{font-weight:700;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:34vw}
#top .sub{color:var(--mute);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:26vw;direction:ltr}
#saved{font-size:12px;padding:2px 9px;border-radius:20px;background:var(--panel2);border:1px solid var(--line);color:var(--mute);white-space:nowrap}
#saved.dirty{color:var(--warn);border-color:#f5c27a;background:#fff8ec}:root[data-theme=dark] #saved.dirty{background:#2d2312}
#top .grow{flex:1}
.cmdk{display:flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--panel2);border-radius:8px;padding:5px 10px;color:var(--mute);cursor:pointer;min-width:220px}
.cmdk kbd{margin-inline-start:auto}
main{overflow:hidden;position:relative;min-width:0;min-height:0}
.ws{position:absolute;inset:0;overflow:auto;padding:18px 22px 40px;display:none}.ws.on{display:block}
.ws.full{padding:0;overflow:hidden}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:0 0 10px}h3{font-size:13.5px;margin:0 0 6px}
.lead{color:var(--mute);margin:0 0 16px;max-width:900px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);box-shadow:var(--sh);padding:14px 16px;min-width:0}
.grid{display:grid;gap:14px}.g2{grid-template-columns:repeat(2,minmax(0,1fr))}.g3{grid-template-columns:repeat(3,minmax(0,1fr))}.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
@media (max-width:1150px){.g3,.g4{grid-template-columns:repeat(2,minmax(0,1fr))}}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.row.end{justify-content:flex-end}.sp{flex:1}
.btn{border:1px solid var(--line);background:var(--panel);border-radius:8px;padding:6px 12px;cursor:pointer;white-space:nowrap;display:inline-flex;align-items:center;gap:6px;line-height:1.2}
.btn:hover{border-color:#a9b4c0}.btn.pri{background:var(--pri);border-color:var(--pri);color:#fff}.btn.acc{background:var(--acc);border-color:var(--acc);color:#fff}
.btn.ghost{background:none;border-color:transparent}.btn.ghost:hover{background:var(--panel2)}.btn.sm{padding:3px 8px;font-size:12px}
.btn.on{background:var(--acc-s);border-color:var(--acc);color:var(--acc);font-weight:600}.btn:disabled{opacity:.5;cursor:default}
.btn.danger:hover{border-color:var(--bad);color:var(--bad)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--panel)}
.seg button{border:0;background:none;padding:6px 12px;cursor:pointer;border-inline-end:1px solid var(--line)}.seg button:last-child{border-inline-end:0}
.seg button.on{background:var(--pri);color:#fff}
label.f{display:block;font-size:12px;color:var(--mute);margin:8px 0 3px}
input[type=text],input[type=number],input:not([type]),select,textarea{width:100%;border:1px solid var(--line);border-radius:7px;padding:6px 8px;background:var(--panel)}
input:focus,select:focus,textarea:focus{outline:2px solid var(--pri-s);border-color:var(--pri)}
textarea{min-height:70px;resize:vertical}
.chk{display:flex;align-items:center;gap:7px;cursor:pointer;margin:5px 0}.chk input{width:16px;height:16px}
.kpi{padding:12px 14px}.kpi .v{font-size:24px;font-weight:700;letter-spacing:-.5px}.kpi .l{color:var(--mute);font-size:12px}
.chip{display:inline-flex;align-items:center;gap:4px;padding:1px 8px;border-radius:20px;font-size:12px;font-weight:600;color:#fff;white-space:nowrap}
.pill{display:inline-block;padding:1px 8px;border-radius:20px;font-size:11.5px;background:var(--panel2);border:1px solid var(--line);color:var(--mute)}
.ok{color:var(--ok)}.warn{color:var(--warn)}.bad{color:var(--bad)}
.hint{color:var(--mute);font-size:12px}.ar{direction:rtl}
.steps{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}
.step{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--panel);cursor:pointer;display:flex;gap:10px;align-items:flex-start}
.step:hover{border-color:var(--pri)}.step .n{width:26px;height:26px;border-radius:50%;background:var(--panel2);border:1px solid var(--line);display:grid;place-items:center;font-weight:700;font-size:12px;flex:none}
.step.done .n{background:var(--ok);color:#fff;border-color:var(--ok)}.step b{display:block}.step span{color:var(--mute);font-size:12px}
/* tables */
.tbar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.tbar input.q{width:200px}
.tw{overflow:auto;border:1px solid var(--line);border-radius:8px;background:var(--panel);max-height:60vh}
table.t{border-collapse:separate;border-spacing:0;width:100%;font-size:12.5px}
table.t th{position:sticky;top:0;background:var(--panel2);font-weight:600;text-align:start;padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap;cursor:pointer;user-select:none;z-index:1}
table.t td{padding:2px 4px;border-bottom:1px solid var(--line);white-space:nowrap}
table.t tr:hover td{background:var(--panel2)}table.t tr.sel td{background:var(--pri-s)}
table.t td input,table.t td select{border:1px solid transparent;background:transparent;padding:3px 5px;border-radius:5px;min-width:60px}
table.t td input:hover,table.t td select:hover{border-color:var(--line)}table.t td input:focus,table.t td select:focus{background:var(--panel);border-color:var(--pri)}
table.t td input[type=number]{width:84px;direction:ltr}table.t td select{min-width:120px}table.t td input[type=checkbox]{min-width:0;width:16px;height:16px}
table.t td.ro{color:var(--mute);padding:4px 8px}table.t td.c{text-align:center}
/* plan */
.split{display:grid;grid-template-columns:minmax(0,1fr) 380px;height:100%}
.split.wide{grid-template-columns:minmax(0,1fr) 460px}
.pane{border-inline-start:1px solid var(--line);background:var(--panel);overflow:auto;padding:14px}
.planwrap{position:relative;height:100%;min-height:0;min-width:0;overflow:hidden;background:var(--panel)}
.planwrap canvas{position:absolute;inset:0;display:block;width:100%;height:100%}
.split>*,.vsplit>*{min-width:0;min-height:0}.pane{position:relative;z-index:1}
.ptools{position:absolute;top:10px;inset-inline-start:10px;display:flex;gap:4px;flex-wrap:wrap;z-index:2;max-width:calc(100% - 20px)}
.ptools .btn{box-shadow:var(--sh)}
.pstat{position:absolute;bottom:8px;inset-inline-end:10px;font-size:11.5px;color:var(--mute);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:2px 8px;direction:ltr}
.legend{position:absolute;bottom:8px;inset-inline-start:10px;font-size:11.5px;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 8px;display:flex;gap:10px}
.legend i{display:inline-block;width:12px;height:10px;border-radius:2px;margin-inline-end:4px;vertical-align:middle}
.vsplit{display:grid;grid-template-rows:minmax(0,1fr) 300px;height:100%}
.bottom{border-top:1px solid var(--line);background:var(--panel);display:flex;flex-direction:column;min-height:0}
.tabs{display:flex;gap:2px;padding:6px 10px 0;border-bottom:1px solid var(--line);flex-wrap:wrap}
.tabs button{border:0;background:none;padding:6px 12px;border-bottom:2px solid transparent;cursor:pointer;color:var(--mute)}
.tabs button.on{color:var(--ink);border-bottom-color:var(--acc);font-weight:600}
.tabbody{flex:1;min-height:0;overflow:auto;padding:8px 10px}
.tabbody .tw{max-height:none}
/* matrix */
.mx td,.mx th{padding:6px 10px}
/* modal / toast / palette */
#veil{position:fixed;inset:0;background:rgba(15,23,42,.45);display:none;z-index:50;align-items:flex-start;justify-content:center;padding-top:9vh}
#veil.on{display:flex}
.modal{background:var(--panel);border-radius:14px;box-shadow:0 20px 50px rgba(0,0,0,.3);width:min(620px,94vw);max-height:80vh;display:flex;flex-direction:column}
.modal.wide{width:min(980px,96vw)}
.modal header{padding:14px 18px;border-bottom:1px solid var(--line);font-weight:700;font-size:15px}
.modal .mb{padding:14px 18px;overflow:auto}.modal footer{padding:12px 18px;border-top:1px solid var(--line);display:flex;gap:8px;justify-content:flex-end}
#pal{width:min(640px,94vw);background:var(--panel);border-radius:14px;box-shadow:0 20px 50px rgba(0,0,0,.35);overflow:hidden}
#pal input{border:0;border-bottom:1px solid var(--line);border-radius:0;padding:14px 18px;font-size:15px}
#pal .items{max-height:52vh;overflow:auto}#pal .it{padding:9px 18px;cursor:pointer;display:flex;gap:10px;align-items:center}
#pal .it.on{background:var(--pri-s)}#pal .it small{color:var(--mute);margin-inline-start:auto}
#toasts{position:fixed;bottom:16px;inset-inline-end:16px;display:flex;flex-direction:column;gap:8px;z-index:60}
.toast{background:#18212b;color:#fff;padding:10px 14px;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.25);max-width:480px;white-space:pre-wrap;animation:tin .18s ease-out}
.toast.ask{border:1px solid #4dabf7;min-width:280px}.toast.ask input{width:100%;margin-top:8px}.askb{display:flex;gap:8px;margin-top:10px}
.toast.err{background:#c92a2a}.toast.ok{background:#2b8a3e}
@keyframes tin{from{transform:translateY(8px);opacity:0}to{transform:none;opacity:1}}
kbd{display:inline-block;border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 5px;font:11px Consolas,monospace;background:var(--panel2);color:var(--mute)}
canvas{direction:ltr}iframe#drawframe{border:0;width:100%;height:100%;display:block;background:#fff}
.empty{padding:40px;text-align:center;color:var(--mute)}
.busy{position:fixed;top:0;left:0;right:0;height:3px;background:linear-gradient(90deg,transparent,var(--acc),transparent);background-size:40% 100%;animation:bz 1s linear infinite;z-index:70;display:none}
@keyframes bz{from{background-position:-40% 0}to{background-position:140% 0}}
.dec{border-inline-start:3px solid var(--pri);padding:8px 12px;margin:8px 0;background:var(--panel2);border-radius:0 8px 8px 0}
.dec b{display:block}.dec .ref{font-size:11.5px;color:var(--mute)}
.ltr{direction:ltr;unicode-bidi:isolate}
#closed{display:none;position:fixed;inset:0;background:var(--rail);color:#fff;z-index:90;align-items:center;justify-content:center;text-align:center;font-size:18px}
</style></head><body>
<div class="busy" id="busy"></div>
<div id="app">
 <nav id="rail"><div class="logo" title="F&G Mapping Suite">F&amp;G</div><div id="railbtns" style="display:contents"></div><div class="grow"></div>
  <button onclick="toggleLang()" title="العربية / English"><svg viewBox="0 0 24 24"><path d="M4 5h9M8.5 3v2M6 5c0 4 3 7 6 8M11 5c0 4-3 8-7 9M13 21l4-9 4 9M14.5 18h5"/></svg><span id="langlbl">EN</span></button>
  <button onclick="toggleTheme()" title="Theme"><svg viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg><span data-t="Theme|المظهر"></span></button>
  <button onclick="quitApp()" title="Close"><svg viewBox="0 0 24 24"><path d="M12 2v10M18.4 6.6a9 9 0 1 1-12.8 0"/></svg><span data-t="Close|إغلاق"></span></button>
 </nav>
 <header id="top"><div style="min-width:0"><div class="title" id="ptitle">F&G Mapping Suite</div><div class="sub" id="ppath"></div></div>
  <span id="saved">-</span><span id="stale" class="chip" style="display:none;background:#e03131;color:#fff;padding:2px 9px;border-radius:9px" title="The 3D model changed after the Detect3D results were imported / الموديل اتغير بعد استيراد نتائج Detect3D">Detect3D ⚠</span><span class="grow"></span>
  <div class="cmdk" onclick="palette()"><svg viewBox="0 0 24 24" width="15" height="15" stroke="currentColor" fill="none" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg><span data-t="Search commands|ابحث عن أي أمر"></span><kbd>Ctrl K</kbd></div>
  <button class="btn ghost" onclick="undo()" title="Ctrl+Z">&#8630;</button><button class="btn ghost" onclick="redo()" title="Ctrl+Y">&#8631;</button>
  <button class="btn" onclick="newStudy()" data-t="New|جديد"></button><button class="btn" onclick="openStudy()" data-t="Open|فتح"></button>
  <button class="btn pri" onclick="saveStudy()" title="Ctrl+S" data-t="Save|حفظ"></button>
 </header>
 <main id="main"></main>
</div>
<div id="veil"></div><div id="toasts"></div>
<input type="file" id="fileup" accept=".fgs,.json" style="display:none">
<div id="closed"><div><span data-t="The program is closed and your work is saved.|تم إغلاق البرنامج وحفظ الشغل."></span><br><span style="font-size:13px;color:#9aa4b2" data-t="You can close this window.|ممكن تقفل الشباك ده."></span></div></div>
<script>
/*APP_JS*/
</script></body></html>
"""

APP_PAGE = APP_HTML.replace("/*APP_JS*/", APP_JS)
