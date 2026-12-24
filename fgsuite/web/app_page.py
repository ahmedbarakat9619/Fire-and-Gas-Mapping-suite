# The unified F&G Mapping Suite web app: one window, the steps of the study on a rail (basis, areas, drawing, risk, coverage,
# Detect3D, effectiveness, justification, report) and a bar with what is missing and what is next. Served by server.py at "/"; the drawing
# workspace embeds the drawing tool ("/draw"). No external files / CDNs - works offline.
from .app_js import APP_JS

APP_HTML = r"""<!DOCTYPE html>
<html lang="ar"><head><meta charset="utf-8"><title>F&G Mapping Suite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#eaeff4;--panel:#fff;--panel2:#f6f8fb;--raised:#eef2f6;--ink:#17212c;--mute:#5b6b7c;--line:#dbe2ea;--line2:#c3cdd8;--acc:#0284c7;--acc-s:#e0f2fe;--acc-ink:#fff;
 --pri:#0284c7;--pri-s:#e0f2fe;--ok:#15803d;--ok-s:#dcfce7;--warn:#b45309;--warn-s:#fef3c7;--bad:#dc2626;--bad-s:#fee2e2;--sh:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08);
 --r:12px;--fa:"Segoe UI","Noto Sans Arabic",Tahoma,system-ui,sans-serif}
:root[data-theme=dark]{--bg:#0d1218;--panel:#141a22;--panel2:#11161e;--raised:#1b232e;--ink:#eef2f6;--mute:#93a2b5;--line:#25303f;--line2:#334255;--acc:#0ea5e9;--acc-s:rgba(14,165,233,.16);--acc-ink:#04131d;
 --pri:#0ea5e9;--pri-s:rgba(14,165,233,.16);--ok:#34d399;--ok-s:rgba(52,211,153,.14);--warn:#fbbf24;--warn-s:rgba(251,191,36,.14);--bad:#f87171;--bad-s:rgba(248,113,113,.14);--sh:0 1px 2px rgba(0,0,0,.4)}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13.5px/1.45 var(--fa);color:var(--ink);background:var(--bg)}
button,input,select,textarea{font:inherit;color:inherit}
#app{display:grid;grid-template-columns:214px minmax(0,1fr);grid-template-rows:52px auto minmax(0,1fr);height:100vh}
#app.mini{grid-template-columns:60px minmax(0,1fr)}
svg.i{width:18px;height:18px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;flex:none}
#top{grid-column:1/3;display:flex;align-items:center;gap:8px;padding:0 12px;background:var(--panel);border-bottom:1px solid var(--line);min-width:0;z-index:6}
#top .logo{width:32px;height:32px;border-radius:9px;background:linear-gradient(135deg,#f97316,#e11d48);display:grid;place-items:center;color:#fff;font-weight:800;font-size:12px;letter-spacing:-.5px;flex:none}
#top .title{font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:30vw}
#top .sub{color:var(--mute);font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:26vw;direction:ltr;text-align:start}
#saved{font-size:12px;padding:2px 9px;border-radius:20px;background:var(--raised);color:var(--mute);white-space:nowrap}
#saved.dirty{color:var(--warn);background:var(--warn-s)}
#stale{background:var(--bad-s)!important;color:var(--bad)!important;border-radius:20px!important}
#top .grow{flex:1}
.cmdk{display:flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--panel2);border-radius:9px;padding:5px 10px;color:var(--mute);cursor:pointer;min-width:190px}
.cmdk kbd{margin-inline-start:auto}
.ib{width:32px;height:32px;border:0;background:none;border-radius:8px;display:grid;place-items:center;cursor:pointer;color:var(--mute);flex:none}.ib:hover{background:var(--raised);color:var(--ink)}.ib.on{background:var(--acc-s);color:var(--acc)}
/* rail = the path of the study */
#rail{grid-row:2/4;grid-column:1;background:var(--panel);border-inline-end:1px solid var(--line);display:flex;flex-direction:column;padding:10px 8px;gap:2px;overflow-y:auto;overflow-x:hidden}
#rail button.nav{border:0;background:none;color:var(--mute);border-radius:10px;padding:7px 8px;cursor:pointer;display:flex;align-items:center;gap:10px;text-align:start;width:100%;position:relative}
#rail button.nav:hover{background:var(--raised);color:var(--ink)}#rail button.nav.on{background:var(--acc-s);color:var(--acc)}
#rail button.nav b{display:block;font-weight:600;font-size:13px;color:var(--ink);line-height:1.25}#rail button.nav.on b{color:var(--acc)}
#rail button.nav small{display:block;font-size:11px;color:var(--mute);line-height:1.3;max-width:150px}
#rail .st{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:700;flex:none;border:2px solid var(--line2);color:var(--mute);background:var(--panel)}
#rail .st.ok{background:var(--ok);border-color:var(--ok);color:var(--panel)}#rail .st.warn{border-color:var(--warn);color:var(--warn)}#rail .st.todo{border-color:var(--acc);color:var(--acc)}
#rail .link{width:2px;height:8px;background:var(--line);margin-inline-start:20px;flex:none}
#rail .sepl{height:1px;background:var(--line);margin:8px 6px;flex:none}#rail .grow{flex:1}
#rail .prog{margin:4px 6px 6px;font-size:11.5px;color:var(--mute)}
#app.mini #rail button.nav span.tx,#app.mini #rail .prog{display:none}#app.mini #rail button.nav{padding:7px 9px}#app.mini #rail .link{margin-inline-start:21px}
.bar{height:6px;border-radius:4px;background:var(--raised);overflow:hidden;position:relative}.bar>i{display:block;height:100%;border-radius:4px;background:var(--acc)}
/* step bar: where am I, what is missing, what is next */
#stepbar{display:flex;align-items:center;gap:10px;padding:8px 16px;background:var(--panel2);border-bottom:1px solid var(--line);min-width:0;position:relative;z-index:4}
#stepbar h1{font-size:15.5px;margin:0;white-space:nowrap}#stepbar .ref{font-size:11px;color:var(--mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;direction:ltr;unicode-bidi:isolate}
#topg{grid-row:2;grid-column:2;min-width:0;position:relative;z-index:4}#coach{display:flex;gap:10px;align-items:center;padding:7px 16px;background:var(--pri-s);border-bottom:1px solid var(--acc);font-size:13px;line-height:1.5}#coach>div{min-width:0;flex:1}#coach small{color:var(--mute);white-space:nowrap}#coach p{display:inline;margin:0;color:var(--mute)}#coach .ok{white-space:nowrap}label.f a{color:var(--acc);text-decoration:none}.strm{border:1px solid var(--line);border-radius:11px;padding:10px 12px;margin-top:10px}.strm.main{border-color:var(--acc);background:var(--panel2)}.plc{border:1px solid var(--line);border-radius:12px;margin-bottom:10px;overflow:hidden}.plc>header{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:8px 10px;background:var(--panel2);border-bottom:1px solid var(--line)}.plc .li{border-radius:0}.plc.none{border-color:var(--bad)}.tip{position:absolute;top:58px;left:50%;transform:translateX(-50%);z-index:2;background:var(--acc);color:var(--acc-ink);border-radius:20px;padding:5px 16px;font-weight:600;font-size:12.5px;pointer-events:none;box-shadow:var(--sh);white-space:nowrap}#stepbar .next.done i{background:var(--ok);color:#fff}#stepbar .next{font:inherit;color:inherit;display:flex;align-items:center;gap:8px;min-width:0;border:1px solid var(--line);border-radius:20px;background:var(--panel);padding:3px 5px 3px 12px;cursor:pointer;max-width:46vw}
[dir=rtl] #stepbar .next{padding:3px 12px 3px 5px}#stepbar .next:hover{border-color:var(--acc)}#stepbar .next span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#stepbar .next i{font-style:normal;background:var(--acc);color:var(--acc-ink);border-radius:14px;padding:2px 10px;font-weight:600;font-size:12px;white-space:nowrap}
.cnt{display:inline-flex;gap:4px;align-items:center;border:0;background:var(--raised);border-radius:20px;padding:3px 10px;cursor:pointer;font-size:12px;white-space:nowrap}.cnt:hover{outline:1px solid var(--line2)}
#chk{position:absolute;top:calc(100% + 4px);inset-inline-start:12px;width:min(520px,92vw);max-height:60vh;overflow:auto;background:var(--panel);border:1px solid var(--line2);border-radius:12px;box-shadow:0 18px 44px rgba(0,0,0,.28);padding:8px;display:none;z-index:20}#chk.on{display:block}
.ci{display:flex;gap:9px;align-items:flex-start;padding:6px 8px;border-radius:8px;width:100%;border:0;background:none;text-align:start}.ci[data-at]{cursor:pointer}.ci[data-at]:hover{background:var(--raised)}
.ci .d{width:18px;height:18px;border-radius:50%;display:grid;place-items:center;font-size:11px;font-weight:800;flex:none;margin-top:1px}
.ci .d.ok{background:var(--ok-s);color:var(--ok)}.ci .d.warn{background:var(--warn-s);color:var(--warn)}.ci .d.todo{background:var(--bad-s);color:var(--bad)}.ci .d.info{background:var(--acc-s);color:var(--acc)}
main{grid-row:3;grid-column:2;overflow:hidden;position:relative;min-width:0;min-height:0}
.ws{position:absolute;inset:0;overflow:auto;padding:16px 18px 40px;display:none}.wrap{max-width:1320px;margin:0 auto}.ws.on{display:block}
.ws.full{padding:0;overflow:hidden}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:0 0 10px}h3{font-size:13.5px;margin:0 0 6px}
.lead{color:var(--mute);margin:0 0 16px;max-width:900px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);box-shadow:var(--sh);padding:14px 16px;min-width:0}
a.btn{color:var(--ink);text-decoration:none}.grid{display:grid;gap:14px}.g2{grid-template-columns:repeat(2,minmax(0,1fr))}.g3{grid-template-columns:repeat(3,minmax(0,1fr))}.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
.g3.fit{grid-template-columns:repeat(auto-fit,minmax(200px,1fr))}.g3.fit>*{overflow-wrap:anywhere}
@media (max-width:1150px){.g3:not(.fit),.g4{grid-template-columns:repeat(2,minmax(0,1fr))}}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.row.end{justify-content:flex-end}.sp{flex:1}
.btn{border:1px solid var(--line);background:var(--panel);border-radius:8px;padding:6px 12px;cursor:pointer;white-space:nowrap;display:inline-flex;align-items:center;gap:6px;line-height:1.2}
.btn:hover{border-color:#a9b4c0}.btn.pri,.btn.acc{background:var(--acc);border-color:var(--acc);color:var(--acc-ink);font-weight:600}
.btn.ghost{background:none;border-color:transparent}.btn.ghost:hover{background:var(--panel2)}.btn.sm{padding:3px 8px;font-size:12px;min-height:28px}
.btn.on{background:var(--acc-s);border-color:var(--acc);color:var(--acc);font-weight:600}.btn:disabled{opacity:.5;cursor:default}
.btn.danger:hover{border-color:var(--bad);color:var(--bad)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--panel)}
.seg button{border:0;background:none;padding:6px 12px;cursor:pointer;border-inline-end:1px solid var(--line)}.seg button:last-child{border-inline-end:0}
.seg button.on{background:var(--acc);color:var(--acc-ink);font-weight:600}
label.f{display:block;font-size:12px;color:var(--mute);margin:8px 0 3px}
input[type=text],input[type=number],input:not([type]),select,textarea{width:100%;border:1px solid var(--line);border-radius:7px;padding:6px 8px;background:var(--panel)}
input:focus,select:focus,textarea:focus{outline:2px solid var(--pri-s);border-color:var(--pri)}
textarea{min-height:70px;resize:vertical}
.chk{display:flex;align-items:center;gap:7px;cursor:pointer;margin:5px 0}.chk input{width:16px;height:16px}
.kpi{padding:12px 14px}.kpi .v{font-size:24px;font-weight:700;letter-spacing:-.5px}.kpi .l{color:var(--mute);font-size:12px}
.chip{display:inline-flex;align-items:center;gap:4px;padding:1px 8px;border-radius:20px;font-size:12px;font-weight:600;color:#fff;white-space:nowrap}
.pill.warn{color:var(--warn);border-color:var(--warn);background:none}.startb{display:flex;flex-direction:column;gap:8px;justify-content:center}.startb .btn{justify-content:flex-start}
[dir=rtl] input[type=number]{direction:ltr;text-align:right}
.pill{display:inline-block;padding:1px 8px;border-radius:20px;font-size:11.5px;background:var(--panel2);border:1px solid var(--line);color:var(--mute)}
.ok{color:var(--ok)}.warn{color:var(--warn)}.bad{color:var(--bad)}
.hint{color:var(--mute);font-size:12px}.ar{direction:rtl}
.steps{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}
.step{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--panel);cursor:pointer;display:flex;gap:10px;align-items:flex-start}
.step:hover{border-color:var(--pri)}.step .n{width:26px;height:26px;border-radius:50%;background:var(--panel2);border:1px solid var(--line);display:grid;place-items:center;font-weight:700;font-size:12px;flex:none}
.step.done .n{background:var(--ok);color:var(--panel);border-color:var(--ok)}.step b{display:block}.step span{color:var(--mute);font-size:12px}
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
.two3{position:absolute;inset:0;display:flex;direction:ltr}.two3>div{position:relative;flex:1 1 0;min-width:0;height:100%;overflow:hidden}.two3>#ly_p3{border-left:1px solid var(--line)}.two3 .g3{cursor:grab;touch-action:none}#ly_leg{bottom:36px}#ly_h3{position:absolute;bottom:8px;left:10px;max-width:calc(100% - 20px);pointer-events:none;font-size:11.5px;color:var(--mute);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:2px 8px}
.planwrap canvas{position:absolute;inset:0;display:block;width:100%;height:100%}
.split>*,.vsplit>*{min-width:0;min-height:0}.pane{position:relative;z-index:1}
.ptools{position:absolute;top:10px;inset-inline-start:10px;display:flex;gap:4px;flex-wrap:wrap;z-index:2;max-width:calc(100% - 20px)}
.ptools .btn{box-shadow:var(--sh)}
.pstat:empty{display:none}.pstat{position:absolute;bottom:8px;inset-inline-end:10px;font-size:11.5px;color:var(--mute);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:2px 8px;direction:ltr}
.legend{position:absolute;bottom:26px;inset-inline-start:10px;font-size:11.5px;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 8px;display:flex;gap:10px}
.legend i{display:inline-block;width:12px;height:10px;border-radius:2px;margin-inline-end:4px;vertical-align:middle}
.vsplit{display:grid;grid-template-rows:minmax(0,1fr) 300px;height:100%}
.bottom{border-top:1px solid var(--line);background:var(--panel);display:flex;flex-direction:column;min-height:0}
.tabs{display:flex;gap:2px;padding:6px 10px 0;border-bottom:1px solid var(--line);flex-wrap:wrap}.drawer .tabs{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}.drawer .tabs button{white-space:nowrap;flex:none}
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
/* studio pieces */
.sect{display:flex;align-items:center;gap:8px;margin:0 0 10px}.sect h2{margin:0}.sect .ref{font-size:11px;color:var(--mute);direction:ltr;unicode-bidi:isolate}
.seg.f{display:flex}.seg.f button{flex:1 1 auto;min-width:0;padding:6px 6px;line-height:1.25}
.pickc{display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.pc{border:1.5px solid var(--line);background:var(--panel);border-radius:11px;padding:10px 12px;cursor:pointer;text-align:start;display:flex;gap:10px;align-items:flex-start;position:relative;min-width:0}
.pc:hover{border-color:var(--line2);background:var(--panel2)}.pc.on{border-color:var(--acc);background:var(--acc-s)}.pc b{display:block;font-size:13px}.pc small{color:var(--mute);font-size:11.5px;line-height:1.35;display:block}
.pc .ico{width:32px;height:32px;border-radius:9px;background:var(--raised);display:grid;place-items:center;flex:none;color:var(--mute)}.pc.on .ico{background:var(--acc);color:var(--acc-ink)}
.pc .bdg{position:absolute;top:-8px;inset-inline-end:10px;background:var(--ok);color:var(--panel);font-size:10.5px;font-weight:700;border-radius:10px;padding:0 7px}
.apps{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(212px,1fr))}
.apps .pc .ico{width:40px;height:40px;border-radius:11px;color:var(--acc);background:var(--acc-s)}.apps .pc .ico svg{width:23px;height:23px}
.fchips{display:flex;gap:6px;flex-wrap:wrap}.fc{border:1px solid var(--line);background:var(--panel);border-radius:20px;padding:4px 12px;cursor:pointer;color:var(--mute);display:inline-flex;align-items:center;gap:6px}.fc:hover{border-color:var(--line2);color:var(--ink)}.fc.on{background:var(--acc);border-color:var(--acc);color:var(--acc-ink);font-weight:600}
.fc.ck.on{background:var(--ok-s);border-color:transparent;color:var(--ok)}.fc.ck::before{content:"+";font-weight:700}.fc.ck.on::before{content:"✓"}
.tiles{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(210px,1fr))}
.tile{border:1px solid var(--line);background:var(--panel);border-radius:12px;padding:10px 12px;cursor:pointer;text-align:start;min-width:0}.tile:hover{border-color:var(--acc)}.tile.on{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc)}
.tile .h{display:flex;gap:6px;align-items:center;font-weight:600;min-width:0}.tile .h span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}.tile .v{font-size:20px;font-weight:700;letter-spacing:-.4px}
.meter{height:8px;border-radius:5px;background:var(--raised);position:relative;margin:7px 0 3px;direction:ltr}.meter>i{position:absolute;inset:0 auto 0 0;border-radius:5px}.meter>u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink);opacity:.75;border-radius:2px}.meter>u.m{opacity:.35}
.sl{margin:10px 0}.sl .t{display:flex;gap:8px;align-items:center;font-size:12.5px}.sl .t b{margin-inline-start:auto;font-size:13.5px;direction:ltr;unicode-bidi:isolate}.sl .t input[type=number]{width:78px;margin-inline-start:auto;text-align:center;direction:ltr;padding:3px 6px}
input[type=range]{width:100%;accent-color:var(--acc);margin:5px 0 0;height:18px;direction:ltr}.sl .n{font-size:11.5px;color:var(--mute)}.sl.bad .n{color:var(--bad)}
.insp{display:flex;flex-direction:column;height:100%;background:var(--panel);border-inline-start:1px solid var(--line);min-width:0}.insp .bd{flex:1;overflow:auto;padding:12px 14px 24px;min-height:0}
.insp .hd{padding:10px 14px;border-bottom:1px solid var(--line);display:flex;gap:8px;align-items:center;min-width:0}.insp .hd b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.grp{border-top:1px solid var(--line);margin:12px -14px 0;padding:10px 14px 0}.grp>h3{color:var(--mute);font-size:11.5px;text-transform:none;font-weight:600;margin-bottom:6px;display:flex;gap:6px;align-items:center}
.li{display:flex;gap:9px;align-items:center;padding:7px 9px;border-radius:9px;cursor:pointer;border:1px solid transparent;width:100%;background:none;text-align:start;min-width:0}.li:hover{background:var(--raised)}.li.on{background:var(--acc-s);border-color:var(--acc)}
.li .m{flex:1;min-width:0}[dir=rtl] .li small[dir=auto]{text-align:right}.li b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.li small{color:var(--mute);display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11.5px}
.gd,.chip{direction:ltr;unicode-bidi:isolate}.gd{display:inline-grid;place-items:center;min-width:24px;height:20px;padding:0 5px;border-radius:6px;font-size:11.5px;font-weight:700;color:#fff}
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 10px}.three{display:grid;grid-template-columns:repeat(3,1fr);gap:0 8px}
.note{border-radius:10px;padding:8px 11px;background:var(--acc-s);font-size:12.5px;margin:8px 0;display:flex;gap:8px;align-items:flex-start}.note.w{background:var(--warn-s)}.note.b{background:var(--bad-s)}.note.g{background:var(--ok-s)}.note .ref{font-size:11px;color:var(--mute);direction:ltr;unicode-bidi:isolate}
.ptools{gap:6px}.tg{display:flex;gap:2px;background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:3px;box-shadow:var(--sh)}.tg button{border:0;background:none;border-radius:8px;padding:5px 9px;cursor:pointer;display:flex;gap:6px;align-items:center;color:var(--mute);white-space:nowrap;font-size:12.5px}.tg button:hover{background:var(--raised);color:var(--ink)}.tg button.on{background:var(--acc);color:var(--acc-ink);font-weight:600}
.drawer{border-top:1px solid var(--line);background:var(--panel);display:flex;flex-direction:column;min-height:0}.drawer .tabs{padding-top:3px}.drawer .tabs .x{margin-inline-start:auto}.drawer.shut .tabbody{display:none}
.ghc{border:1px solid var(--acc);border-radius:12px;padding:10px 12px;margin:10px 0;background:var(--panel2)}.ghc h2{font-size:14px}.ghc .li .ltr{white-space:nowrap}.alts{width:100%;border-collapse:collapse;font-size:12.5px;margin:4px 0 8px}.alts th{font-weight:500;color:var(--mute);text-align:start;padding:3px 6px}.alts td{padding:6px;border-top:1px solid var(--line)}.alts tr[data-alt]{cursor:pointer}.alts tr[data-alt]:hover{background:var(--raised)}.alts tr.on td{background:var(--raised);box-shadow:inset 0 2px 0 var(--acc)}[dir=rtl] #ly_hud{right:auto;left:12px}.rkh{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-bottom:12px}.rkh .big{width:54px;height:54px;border-radius:14px;display:grid;place-items:center;font-size:24px;font-weight:800;color:#fff;flex:none}.lnk{border:0;background:none;color:var(--acc);font-weight:700;cursor:pointer;padding:0;font-size:inherit}.rkt{margin-bottom:16px}.rkt td{vertical-align:middle;padding:7px 9px}.rkt table.t th,.rkt table.t td{white-space:normal}.rkt td .ltr{white-space:nowrap}.rkt td:last-child{white-space:normal;min-width:130px}.rkt tr[data-eq]{cursor:pointer}.rkh>div:not([style*=center]){flex:1 1 220px!important}@media (max-width:1500px){.rkt td{padding:6px 6px}.rkt table.t th{padding:6px}.rkt td:first-child{overflow-wrap:anywhere;min-width:90px}.rkt td:last-child{min-width:100px}}.rkt tr.none td{opacity:.55}.rkt tr.top td:last-child,.rkt tr.tie td:last-child{font-weight:600}.rkt tr.hov td{background:var(--raised)}g.hov circle,g.hov rect{stroke:var(--acc);stroke-width:3px}g.hov rect{stroke-width:.4px}.rkg{grid-template-columns:minmax(0,1.6fr) minmax(200px,1fr);margin-bottom:16px;align-items:start}@media(max-width:1350px){.rkg{grid-template-columns:minmax(0,1fr)}}.ownx{display:inline-flex;gap:4px}.ownx input{width:170px;border-radius:16px;padding:3px 12px}#ly_hud{position:absolute;top:56px;right:12px;z-index:2;background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:4px 12px;box-shadow:var(--sh);display:flex;gap:6px;align-items:baseline;pointer-events:none}#ly_hud b{font-size:22px;letter-spacing:-.5px}#ly_hud small{color:var(--mute)}#ly_hud i{font-style:normal;font-weight:700;font-size:13px}#ly_hud .up{color:var(--ok)}#ly_hud .dn{color:var(--bad)}.needs input{border-color:var(--warn)}.ghb{position:sticky;bottom:0;background:var(--panel);padding:10px 0 12px;flex-wrap:wrap}
.ghch{width:100%;margin:8px 0;border-collapse:collapse;font-size:12.5px}.ghch th{text-align:start;font-weight:600;color:var(--mute);padding:4px 0}.ghch td{padding:5px 0;border-top:1px solid var(--line);vertical-align:top}.ghch td.ltr{text-align:start}
.vs2{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;height:100%;min-width:0}.vs2>.drawer{height:38vh}.vs2>.drawer.shut{height:auto}
.stripw{display:flex;min-width:0;background:var(--panel2);border-bottom:1px solid var(--line)}.stripw .strip{flex:1;min-width:0;border-bottom:0}.sfind{flex:0 0 160px;padding:10px 12px;border-inline-end:1px solid var(--line);display:grid;gap:8px;align-content:center;font-size:12px}.strip{display:flex;gap:8px;overflow-x:auto;padding:8px 12px;background:var(--panel2);border-bottom:1px solid var(--line)}.strip .tile{flex:0 0 190px;padding:7px 10px}
.lay3{display:grid;grid-template-rows:auto minmax(0,1fr);height:100%}
.dcard{border:1px solid var(--line);border-inline-start:3px solid var(--acc);border-radius:10px;padding:10px 12px;background:var(--panel);margin-bottom:8px}.dcard b{display:block}.dcard .ref{font-size:11.5px;color:var(--mute);direction:ltr;unicode-bidi:isolate}.dcard.mine{border-inline-start-color:#8b5cf6}
.step.warn .n{border-color:var(--warn);color:var(--warn)}
details.fold{padding:0}details.fold>summary{display:flex;align-items:center;gap:10px;padding:11px 14px;cursor:pointer;list-style:none;border-radius:12px;user-select:none}details.fold>summary::-webkit-details-marker{display:none}details.fold>summary:hover{background:var(--raised)}
details.fold>summary .m{flex:1;min-width:0}details.fold>summary b{display:block;font-size:13.5px}details.fold>summary small{display:block;color:var(--mute);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}details.fold>summary>svg{width:17px;height:17px;color:var(--mute);transition:transform .15s;flex:none}details.fold[open]>summary>svg{transform:rotate(180deg)}
details.fold>summary>i{font-style:normal;font-size:11.5px;font-weight:600;border-radius:12px;padding:2px 9px;flex:none}details.fold>summary>i.warn{background:var(--warn-s,rgba(250,176,5,.16));color:var(--warn)}details.fold>summary>i.bad{background:rgba(220,38,38,.14);color:var(--bad)}details.fold>.fb{padding:4px 14px 14px;border-top:1px solid var(--line)}details.fold .fb>.ref{margin-top:10px;color:var(--mute);font-size:11px}
.basis{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(430px,100%),1fr));align-items:start}.basis>.grid{gap:10px}.pickc.start{grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr))}.pickc.start .pc{padding:16px;border-color:var(--acc)}.pickc.start .pc b{font-size:15px}
.needl{border:1px solid var(--line);border-radius:12px;background:var(--panel);padding:4px;margin-bottom:6px}.needl .go{color:var(--acc);font-weight:600;font-size:12.5px;flex:none}.btn.big{width:100%;justify-content:center;padding:12px;font-size:15px}
.isar{display:grid;grid-template-columns:18px 1fr auto;gap:10px;padding:8px 2px;border-bottom:1px solid var(--line);align-items:start}.isar input{margin-top:5px}.isar:last-child{border:0}
.dline{border-bottom:1px solid var(--line)}.dline>summary{cursor:pointer;padding:8px 4px;display:flex;gap:10px;align-items:baseline;list-style:none}.dline>summary::-webkit-details-marker{display:none}.dline>summary b{font-weight:600;flex:0 1 auto}.dline>summary span{color:var(--acc);flex:1;text-align:end;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12.5px}.dline[open]>summary span{white-space:normal}.dline>div{padding:0 4px 10px;color:var(--mute);line-height:1.6}
.ptools .rare{display:none}.ptools.all .rare{display:flex}.ptools.all [data-rare]{display:none}
#rail .gcap{border:0;background:none;text-align:start;font:600 11px inherit;font-size:11px;color:var(--mute);padding:10px 10px 3px;letter-spacing:.2px}#rail button.gcap{cursor:pointer}#rail button.gcap:hover{color:var(--ink)}#rail button.nav[hidden]{display:none}#rail button.nav small em{font-style:normal}#app.mini #rail .gcap{font-size:0;height:9px;padding:0;margin:4px 8px 0;border-top:1px solid var(--line)}
#stepbar .ttl{min-width:0;flex:0 1 auto}#stepbar .ttl small{display:block;color:var(--mute);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#chk .ref{padding:6px 10px 2px}
details.adv>summary{cursor:pointer;color:var(--mute);padding:6px 0;user-select:none}
.wrapb .btn{white-space:normal;min-width:0;height:auto}
#toasts{pointer-events:none;position:fixed;bottom:26px;left:50%;transform:translateX(-50%);display:flex;flex-direction:column;align-items:center;gap:8px;z-index:60}
.toast{background:#18212b;color:#fff;padding:10px 14px;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.25);max-width:480px;white-space:pre-wrap;animation:tin .18s ease-out}
.toast.ask{pointer-events:auto;border:1px solid #4dabf7;min-width:280px}.toast.ask input{width:100%;margin-top:8px}.askb{display:flex;gap:8px;margin-top:10px}
.toast.err{background:#c92a2a}.toast.ok{background:#2b8a3e}
@keyframes tin{from{transform:translateY(8px);opacity:0}to{transform:none;opacity:1}}
kbd{display:inline-block;border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 5px;font:11px Consolas,monospace;background:var(--panel2);color:var(--mute)}
canvas{direction:ltr}iframe#drawframe{border:0;width:100%;height:100%;display:block;background:#fff}
.empty{padding:40px;text-align:center;color:var(--mute)}
.card.fold{color:var(--ink)}
#busy{position:fixed;top:0;left:0;right:0;height:3px;background:linear-gradient(90deg,transparent,var(--acc),transparent);background-size:40% 100%;animation:bz 1s linear infinite;z-index:70;display:none}
@keyframes bz{from{background-position:-40% 0}to{background-position:140% 0}}
.dec{border-inline-start:3px solid var(--pri);padding:8px 12px;margin:8px 0;background:var(--panel2);border-radius:0 8px 8px 0}
.dec b{display:block}.dec .ref{font-size:11.5px;color:var(--mute)}
.ltr{direction:ltr;unicode-bidi:isolate}[dir=rtl] small.ltr{text-align:right}
#closed{display:none;position:fixed;inset:0;background:#0d1218;color:#fff;z-index:90;align-items:center;justify-content:center;text-align:center;font-size:18px}
</style></head><body>
<div class="busy" id="busy"></div>
<div id="app">
 <header id="top"><div class="logo">F&amp;G</div><div style="min-width:0"><div class="title" id="ptitle">F&G Mapping Suite</div><div class="sub" id="ppath"></div></div>
  <span id="saved">-</span><span id="stale" class="chip" style="display:none;padding:2px 9px" title="The 3D model changed after the Detect3D results were imported / الموديل اتغير بعد استيراد نتائج Detect3D">Detect3D ⚠</span><span class="grow"></span>
  <div class="cmdk" onclick="palette()"><svg class="i" viewBox="0 0 24 24" style="width:15px;height:15px"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg><span data-t="Search commands|ابحث عن أي أمر"></span><kbd>Ctrl K</kbd></div>
  <button class="ib" onclick="undo()" title="Ctrl+Z"><svg class="i" viewBox="0 0 24 24"><path d="M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3"/></svg></button><button class="ib" onclick="redo()" title="Ctrl+Y"><svg class="i" viewBox="0 0 24 24"><path d="M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3"/></svg></button>
  <button class="btn" onclick="newStudy()" data-t="New|جديد"></button><button class="btn" onclick="openStudy()" data-t="Open|فتح"></button>
  <button class="btn pri" onclick="saveStudy()" title="Ctrl+S" data-t="Save|حفظ"></button>
  <button class="ib" onclick="toggleLang()" title="العربية / English" style="font-weight:700;font-size:12.5px"><span id="langlbl">EN</span></button>
  <button class="ib" onclick="toggleTheme()" title="Theme / المظهر"><svg class="i" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg></button>
  <button class="ib" onclick="quitApp()" title="Close / إغلاق"><svg class="i" viewBox="0 0 24 24"><path d="M12 2v10M18.4 6.6a9 9 0 1 1-12.8 0"/></svg></button>
 </header>
 <nav id="rail"></nav>
 <div id="topg"><div id="stepbar"></div></div>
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
