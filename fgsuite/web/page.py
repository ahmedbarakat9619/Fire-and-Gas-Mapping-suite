# Single-page UI of the DXF -> Detect3D converter (served by server.py; no external files / CDNs - works offline).
# The page is assembled from three Python string modules: this one (HTML + CSS), page_js.py (plan view, trace
# tools, tables) and page_3d.py (WebGL 3D preview).
from .page_3d import JS_3D
from .page_js import JS_MAIN

HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>F&G Suite - DXF to Detect3D</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#f4f6f8;--panel:#fff;--ink:#1f2933;--mute:#6b7785;--line:#d9dee3;--acc:#c2410c;--acc2:#1864ab;--ok:#2b8a3e;--bad:#c92a2a;--hi:#fff4e6}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13px/1.35 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg)}
#app{display:grid;grid-template-columns:330px 1fr;grid-template-rows:44px 1fr 270px;height:100vh}
header{grid-column:1/3;display:flex;align-items:center;gap:10px;padding:0 14px;background:#1f2933;color:#fff}
header b{font-size:15px;white-space:nowrap}header .sub{color:#c7ced6;font-size:12px;white-space:nowrap}header .grow{flex:1}
#hdrfile{overflow:hidden;text-overflow:ellipsis;direction:rtl;max-width:40vw}header button{white-space:nowrap}
header button{background:#3e4c59;color:#fff;border-color:#52606d}header button:hover{border-color:#fff}
header button.x:hover{background:#c92a2a;border-color:#c92a2a}
#side{grid-row:2/4;overflow-y:auto;overflow-x:hidden;background:var(--panel);border-right:1px solid var(--line);padding:6px 10px 30px}
#main{position:relative;overflow:hidden;background:#fff}
#bottom{background:var(--panel);border-top:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
canvas{display:block;width:100%;height:100%}
#cv{cursor:grab}#gl{display:none;cursor:grab}
.step{border:1px solid var(--line);border-radius:6px;margin:7px 0;background:#fbfcfd}
.step>.hd{padding:7px 9px;font-weight:600;cursor:pointer;user-select:none;display:flex;align-items:center;gap:6px}
.step>.hd .n{display:inline-block;min-width:20px;height:20px;border-radius:50%;background:#adb5bd;color:#fff;text-align:center;line-height:20px;font-size:12px}
.step.done>.hd .n{background:var(--ok)}.step.open>.hd .n{background:var(--acc)}
.step>.hd .st{margin-left:auto;font-weight:400;font-size:11px;color:var(--mute)}
.step>.bd{display:none;padding:2px 10px 10px}.step.open>.bd{display:block}.step.open{border-color:#f0b48a;background:#fff}
label{display:block;color:var(--mute);font-size:12px;margin:6px 0 2px}
input[type=text],input[type=number],select{width:100%;padding:4px 6px;border:1px solid var(--line);border-radius:4px;font:inherit;background:#fff}
input[type=number]{padding:3px 4px}
button{font:inherit;padding:5px 10px;border:1px solid var(--line);border-radius:4px;background:#fff;cursor:pointer;color:var(--ink)}
button:hover{border-color:#9aa5b1}button.p{background:var(--acc);color:#fff;border-color:var(--acc)}button.b{background:var(--acc2);color:#fff;border-color:var(--acc2)}
button.on{background:var(--hi);border-color:var(--acc);color:var(--acc);font-weight:600}
button:disabled{opacity:.45;cursor:default}
.row{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.row>*{flex:1;min-width:0}.row>button{flex:0 0 auto}
.kv{font-size:12px;color:var(--mute)}.kv b{color:var(--ink)}
.hint{font-size:12px;color:var(--mute);margin:4px 0}
.ar{direction:rtl;text-align:right;font-size:12.5px;color:#334e68;background:#f0f4f8;border-radius:4px;padding:5px 7px;margin:4px 0}
.big{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:6px 0}
.big button{padding:7px 6px;text-align:left;line-height:1.2}.big button small{display:block;color:var(--mute);font-weight:400;font-size:11px}
.big button.on small{color:#a14d1a}
kbd{display:inline-block;border:1px solid #c5ccd3;border-bottom-width:2px;border-radius:3px;padding:0 4px;font:11px Consolas,monospace;background:#fff;color:#333}
#viewtabs{position:absolute;top:8px;left:50%;transform:translateX(-50%);display:flex;background:rgba(255,255,255,.95);border:1px solid var(--line);border-radius:6px;overflow:hidden;z-index:3}
#viewtabs button{border:none;border-radius:0;padding:5px 16px}
#tools{position:absolute;top:8px;left:8px;display:flex;flex-direction:column;gap:3px;background:rgba(255,255,255,.95);padding:4px;border:1px solid var(--line);border-radius:6px;z-index:2}
#tools button{padding:3px 7px;font-size:12px;text-align:left;min-width:100px}
#tools .sep{height:1px;background:var(--line);margin:2px 0}
#tools label{display:flex;align-items:center;gap:4px;margin:1px 2px;color:var(--ink)}
#guide{position:absolute;bottom:8px;left:50%;transform:translateX(-50%);background:rgba(31,41,51,.92);color:#fff;padding:6px 12px;border-radius:6px;font-size:12.5px;max-width:70%;text-align:center;z-index:2}
#guide kbd{background:#3e4c59;color:#fff;border-color:#52606d}
#status{position:absolute;bottom:8px;right:8px;background:rgba(255,255,255,.92);border:1px solid var(--line);padding:3px 8px;border-radius:4px;font-size:11.5px;color:var(--mute);z-index:2}
#legend{position:absolute;top:8px;right:8px;background:rgba(255,255,255,.92);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font-size:11px;z-index:2}
#legend span{display:inline-block;width:12px;height:9px;margin-right:4px;vertical-align:middle;border-radius:2px}
#typed{position:absolute;display:none;z-index:4;background:#fff;border:2px solid var(--acc);border-radius:4px;padding:3px}
#typed input{width:140px}
#popup{position:absolute;display:none;z-index:5;background:#fff;border:1px solid #9aa5b1;border-radius:6px;padding:8px;box-shadow:0 4px 14px rgba(0,0,0,.18);max-width:340px}
#popup .t{font-weight:600;margin-bottom:4px}#popup button{margin:3px 3px 0 0}
.tabs{display:flex;gap:2px;padding:4px 8px 0;border-bottom:1px solid var(--line);align-items:flex-end}
.tabs button{border-bottom:none;border-radius:5px 5px 0 0;background:#eef1f4}.tabs button.on{background:#fff;color:var(--ink);border-color:var(--line)}
.tabs .grow{flex:1}
.bulk{display:flex;gap:5px;align-items:center;padding:5px 8px;border-bottom:1px solid var(--line);flex-wrap:wrap;font-size:12px}
.bulk input,.bulk select{width:auto}.bulk input[type=number]{width:64px}.bulk .sep{width:1px;height:18px;background:var(--line)}
.tw{overflow:auto;flex:1;min-height:0}
table{border-collapse:collapse;width:100%;font-size:12px}
th,td{border-bottom:1px solid #edf0f2;padding:2px 4px;text-align:left;white-space:nowrap}
th{position:sticky;top:0;background:#f8f9fa;z-index:1;font-weight:600}
td input[type=number]{width:66px}td input[type=text]{width:110px}td select{width:auto}td input[type=color]{width:26px;height:18px;padding:0;border:none}
tr.sel td{background:var(--hi)}tr.off td{color:#9aa5b1}tr.cand td{background:#f8f0fc}
.badge{display:inline-block;padding:1px 6px;border-radius:9px;font-size:11px;color:#fff}.ok{background:var(--ok)}.bad{background:var(--bad)}
#toast{position:fixed;right:16px;bottom:16px;max-width:460px;background:#1f2933;color:#fff;padding:9px 12px;border-radius:6px;display:none;white-space:pre-wrap;z-index:9}
#toast.err{background:var(--bad)}
.layers td:first-child{max-width:140px;overflow:hidden;text-overflow:ellipsis}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px}
a{color:var(--acc2)}
#closed{display:none;position:fixed;inset:0;background:#1f2933;color:#fff;z-index:20;align-items:center;justify-content:center;font-size:18px;text-align:center}
</style></head><body>
<div id="app">
<header><b>F&G Mapping Suite</b><span class="sub">DXF &rarr; Detect3D (2D + 3D) &middot; local tool &middot; v5.0</span><span class="grow"></span>
<span class="sub" id="hdrfile">no drawing</span><button onclick="undo()" title="Undo (Ctrl+Z)">&#8630; Undo</button><button onclick="redo()" title="Redo (Ctrl+Y)">&#8631; Redo</button>
<button id="tostudy" style="display:none;background:#e8590c;color:#fff;border-color:#e8590c" onclick="toStudy()" title="Copy pipes, valves, surfaces and confirmed leaks into the study (Plant)">&#8680; Send to study</button><button class="x" onclick="closeTool()" title="Save the session and stop the local tool">&#10005; Close tool</button></header>

<aside id="side">
 <div class="step open" id="st1"><div class="hd" onclick="openStep(1)"><span class="n">1</span>Open drawing<span class="st" id="st1s"></span></div><div class="bd">
  <div class="ar">افتح ملف DXF من الجهاز (المسار كامل) أو ارفعه، أو كمّل جلسة محفوظة.</div>
  <label>DXF file on this PC (full path)</label>
  <div class="row"><input type="text" id="path" placeholder="C:\Projects\VR2\Valve_Room_2.dxf"><button onclick="browseDxf()" title="Choose the DXF on this PC">Browse…</button><button class="p" onclick="openPath()">Open</button></div>
  <label>or upload</label><input type="file" id="upl" accept=".dxf" onchange="upload(this)">
  <div id="info" class="kv" style="margin-top:6px"></div>
  <label>or continue a saved session (JSON path)</label><div class="row"><input type="text" id="sesspath"><button onclick="loadSession()">Load</button></div>
  <p class="hint">DWG: in AutoCAD use SAVEAS &rarr; AutoCAD 2018 DXF first. The session is saved automatically.</p>
 </div></div>

 <div class="step" id="st2"><div class="hd" onclick="openStep(2)"><span class="n">2</span>Units, window &amp; origin<span class="st" id="st2s"></span></div><div class="bd">
  <div class="ar">اتأكد من الوحدات، اسحب مستطيل حول منطقة الدراسة، وبعدين انقر نقطة الأصل (0,0) زي ركن السور.</div>
  <div class="row"><div><label>Drawing units</label><select id="units" onchange="setSettings({units:this.value})"></select></div>
  <div><label>Rotation (deg)</label><input type="number" id="rot" step="0.5" onchange="setSettings({rot_deg:+this.value})"></div></div>
  <div class="kv" id="unitsWhy"></div>
  <div class="row" style="margin-top:6px"><button data-m="window" onclick="setMode('window')">&#9633; Pick window</button><button onclick="clearWindow()">Whole drawing</button></div>
  <div class="row" style="margin-top:4px"><button data-m="origin" onclick="setMode('origin')">&#8982; Pick origin</button></div>
  <div class="kv" id="frame" style="margin-top:4px"></div>
  <p class="hint">Local frame: metres, X = East, Y = North.</p>
 </div></div>

 <div class="step" id="st3"><div class="hd" onclick="openStep(3)"><span class="n">3</span>Layers<span class="st" id="st3s"></span></div><div class="bd">
  <div class="ar">خلّي الـ layers اللي مش محتاجها <b>hide</b>. الـ <b>annotation</b> (نصوص، محاور، أبعاد) بتظهر في الـ 2D بس ومش بتدخل في التتبع.</div>
  <table class="layers"><thead><tr><th>Layer</th><th>#</th><th>Role</th></tr></thead><tbody id="layers"></tbody></table>
 </div></div>

 <div class="step" id="st4"><div class="hd" onclick="openStep(4)"><span class="n">4</span>Surfaces (trace) &#9733;<span class="st" id="st4s"></span></div><div class="bd">
  <div class="ar">ارسم كل سطح: انقر جوّه المساحة، أو اتتبّع الحافة، أو اختار خط مقفول. كل سطح له بداية <b>Z0</b> وارتفاع. لو رسمته جوّه سطح تاني هيتحط فوقه تلقائياً.</div>
  <div class="big">
   <button data-m="pick" onclick="setMode('pick')"><b>Pick inside</b><small>click in an area <kbd>P</kbd></small></button>
   <button data-m="walk" onclick="setMode('walk')"><b>Walk edge</b><small>click the corners <kbd>W</kbd></small></button>
   <button data-m="entity" onclick="setMode('entity')"><b>Closed entity</b><small>polyline / circle <kbd>E</kbd></small></button>
   <button data-m="box" onclick="setMode('box')"><b>Box</b><small>drag a rectangle <kbd>B</kbd></small></button>
   <button data-m="split" onclick="setMode('split')"><b>Split</b><small>cut a surface in two <kbd>S</kbd></small></button>
   <button data-m="level" onclick="setMode('level')"><b>Level from text</b><small>EL / TOS / H= <kbd>L</kbd></small></button>
  </div>
  <label style="margin-top:8px;font-weight:600;color:var(--ink)">New items</label>
  <div class="row"><div><label>Shape</label><select id="newshape" title="how the traced outline becomes 3D">
    <option value="prism">Extrusion (any outline)</option><option value="vcyl">Vertical cylinder</option><option value="hcyl">Horizontal cylinder</option><option value="sphere">Sphere</option><option value="riser">Vertical pipe / riser</option></select></div>
   <div><label>Class (choose or type any name)</label><input id="newcls" list="clslist" onchange="clsDefaults()" placeholder="equipment"></div></div>
  <datalist id="clslist"></datalist>
  <div class="row"><div><label>Z0 bottom (m)</label><input type="number" step="0.05" id="newz0" value="0"></div>
   <div><label>Height (m)</label><input type="number" step="0.05" id="newh" value="2.5"></div></div>
  <p class="hint">The shape is fitted to the traced outline: a cylinder / sphere takes the outline's width as its diameter; a horizontal cylinder lies along the long side. Change it later in the table (shape column).</p>
  <label style="display:flex;gap:6px;align-items:flex-start;color:var(--ink)"><input type="checkbox" id="autorel" checked style="margin-top:2px"> drawn inside another surface &rarr; sits on top of it (a pit &rarr; hole in it)</label>
  <details style="margin-top:6px"><summary class="kv">Trace tolerances</summary>
   <div class="row"><div><label>Snap (mm)</label><input type="number" id="tsnap" step="1" min="0.1"></div><div><label>Close gaps up to (mm)</label><input type="number" id="tgap" step="5" min="0"></div><button onclick="saveTol()" style="margin-top:18px">Apply</button></div>
   <label style="display:flex;gap:6px;align-items:center;color:var(--ink)"><input type="checkbox" id="tpipe" checked onchange="saveTol()"> pipes do not cut areas (Pick inside)</label>
   <div class="kv" id="gstats"></div>
  </details>
  <details style="margin-top:6px"><summary class="kv">Suggest (optional automatic proposals)</summary>
   <p class="hint">Runs the automatic recogniser. Its results appear as <b>candidates</b> (purple, not exported) in the Candidates tab - accept the good ones. Your traced surfaces are kept.</p>
   <div class="row"><div><label>Default pipe CL (m)</label><input type="number" step="0.05" id="df_pipe_cl_z"></div><div><label>Min vessel r (m)</label><input type="number" step="0.05" id="df_min_vessel_r"></div></div>
   <div class="row" style="margin-top:6px"><button onclick="suggestRun()">Suggest</button></div><div id="recsum" class="kv"></div>
  </details>
 </div></div>

 <div class="step" id="st5"><div class="hd" onclick="openStep(5)"><span class="n">5</span>Piping, valves &amp; leaks<span class="st" id="st5s"></span></div><div class="bd">
  <div class="ar"><b>Trace pipe</b>: انقر مرة واحدة على أي خط في الماسورة وهي هتتتبع لوحدها كل المسار بالأكواع والمحابس لحد آخرها. <b>Route</b>: ارسم أي مسار بنفسك (أفقي ورأسي). المقاس والقطر بيتقروا من الرسمة.</div>
  <div class="big">
   <button data-m="tpipe" onclick="setMode('tpipe')"><b>Trace pipe</b><small>one click, follows elbows <kbd>T</kbd></small></button>
   <button data-m="route" onclick="setMode('route')"><b>Route</b><small>any path, risers <kbd>R</kbd></small></button>
   <button data-m="cline" onclick="setMode('cline')"><b>Centre line</b><small>single-line pipe <kbd>K</kbd></small></button>
   <button data-m="pipe2e" onclick="setMode('pipe2e')"><b>Pipe by edges</b><small>click both edge lines</small></button>
   <button data-m="valve" onclick="setMode('valve')"><b>Valve</b><small>click on a pipe</small></button>
   <button data-m="leak" onclick="setMode('leak')"><b>Leak source</b><small>click on a pipe</small></button>
  </div>
  <div class="row"><div><label>Size (Route / Centre line)</label><select id="newnps"></select></div><div><label>CL elevation (m)</label><input type="number" step="0.01" id="newcl" value="1.0"></div></div>
  <div class="row"><div><label>Elbows (Route)</label><select id="newbend"><option value="0">sharp corners</option><option value="1">R = 1 D (short)</option><option value="1.5" selected>R = 1.5 D (long)</option><option value="3">R = 3 D</option><option value="5">R = 5 D (bend)</option></select></div>
   <div><label>&nbsp;</label><label style="display:flex;gap:5px;align-items:center;color:var(--ink);margin:0"><input type="checkbox" id="gapleaks" checked> valves / flanges found by Trace &rarr; leak proposals</label></div></div>
  <p class="hint">Vertical legs: in Route type <kbd>z</kbd> + level (e.g. <kbd>z4.5</kbd>). Risers drawn as circles: Shape = "Vertical pipe / riser" + Closed entity. Several pipes / a rack = select them and <b>Group</b> (<kbd>Ctrl+G</kbd>).</p>
  <p class="hint">Z from a drawing text: select pipes, then <b>Level from text</b> and click the text (CL EL / B.O.P / T.O.P).</p>
 </div></div>

 <div class="step" id="st6"><div class="hd" onclick="openStep(6)"><span class="n">6</span>Check in 3D<span class="st" id="st6s"></span></div><div class="bd">
  <div class="ar">شوف الموديل 3D: لف بالزرار الشمال، حرّك بالزرار اليمين، وزوم بالعجلة. النقر على مجسم بيحدد صفه في الجدول.</div>
  <div class="row"><button class="b" onclick="setView('3d')">Open 3D view</button><button onclick="setView('2d')">Back to plan</button></div>
  <div class="kv" id="warns" style="margin-top:6px"></div>
 </div></div>

 <div class="step" id="st7"><div class="hd" onclick="openStep(7)"><span class="n">7</span>Export<span class="st" id="st7s"></span></div><div class="bd">
  <label>Output folder</label><input type="text" id="outdir">
  <div class="row" style="margin-top:6px"><button class="p" onclick="doExport()">Export 2D + 3D</button></div>
  <div id="exp" style="margin-top:8px"></div>
  <p class="hint">2D local DXF, 3D obstructions DXF (3DFACE), Detect3D items xlsx (CAD Creation boxes, a "use 3D DXF import" list, leak sources), CSV, overlay PNG, session JSON. Candidates and excluded items are not exported.</p>
 </div></div>
</aside>

<main id="main"><canvas id="cv"></canvas><canvas id="gl"></canvas>
 <div id="viewtabs"><button id="vt2" class="on" onclick="setView('2d')">Plan (2D)</button><button id="vt3" onclick="setView('3d')">3D view</button></div>
 <div id="tools">
  <button data-m="pan" onclick="setMode('pan')" title="Drag to pan, wheel to zoom (Esc)">&#9995; Pan <kbd>Esc</kbd></button>
  <button data-m="select" onclick="setMode('select')" title="Click; drag left-to-right = inside, right-to-left = touched; Shift/Ctrl add">&#11016; Select <kbd>V</kbd></button>
  <button data-m="move" onclick="setMode('move')">&#10021; Move <kbd>M</kbd></button>
  <button data-m="copy" onclick="setMode('copy')">&#10697; Copy <kbd>C</kbd></button>
  <button data-m="rotate" onclick="setMode('rotate')">&#10227; Rotate <kbd>O</kbd></button>
  <div class="sep"></div>
  <button data-m="pick" onclick="setMode('pick')">Pick inside <kbd>P</kbd></button>
  <button data-m="walk" onclick="setMode('walk')">Walk edge <kbd>W</kbd></button>
  <button data-m="entity" onclick="setMode('entity')">Closed entity <kbd>E</kbd></button>
  <button data-m="box" onclick="setMode('box')">Box <kbd>B</kbd></button>
  <button data-m="split" onclick="setMode('split')">Split <kbd>S</kbd></button>
  <button data-m="level" onclick="setMode('level')">Level text <kbd>L</kbd></button>
  <div class="sep"></div>
  <button data-m="tpipe" onclick="setMode('tpipe')">Trace pipe <kbd>T</kbd></button>
  <button data-m="route" onclick="setMode('route')">Route <kbd>R</kbd></button>
  <button data-m="leak" onclick="setMode('leak')">Leak</button>
  <button data-m="measure" onclick="setMode('measure')">Measure <kbd>D</kbd></button>
  <div class="sep"></div>
  <button onclick="fit()">Fit view <kbd>F</kbd></button>
  <label><input type="checkbox" id="snap" checked> Snap</label>
  <label><input type="checkbox" id="ortho"> Ortho <kbd>F8</kbd></label>
  <label><input type="checkbox" id="showtx" checked onchange="draw()"> Texts</label>
  <label><input type="checkbox" id="showex" checked onchange="draw()"> Excluded</label>
 </div>
 <div id="legend"></div>
 <div id="guide">Open a DXF to start.</div>
 <div id="status">-</div>
 <div id="typed"><input type="text" id="typedin" placeholder="length   or   length&lt;angle"></div>
 <div id="popup"></div>
</main>

<section id="bottom">
 <div class="tabs"><button id="tb_surf" class="on" onclick="tab('surf')">Surfaces</button><button id="tb_pipe" onclick="tab('pipe')">Pipes &amp; valves</button><button id="tb_leak" onclick="tab('leak')">Leak sources</button><button id="tb_cand" onclick="tab('cand')">Candidates</button>
  <span class="grow"></span><span class="kv" id="counts" style="padding:0 8px 4px"></span></div>
 <div class="bulk" id="bulk"></div>
 <div class="tw"><table><thead id="th"></thead><tbody id="tb"></tbody></table></div>
</section>
</div>
<div id="toast"></div>
<div id="closed"><div>The tool is closed and your work is saved.<br><span style="font-size:13px;color:#c7ced6">You can close this browser tab.</span></div></div>
<script>
/*JS_MAIN*/
/*JS_3D*/
</script></body></html>
"""

PAGE = HTML.replace("/*JS_MAIN*/", JS_MAIN).replace("/*JS_3D*/", JS_3D)
