# Single-page UI of the DXF -> Detect3D converter (served by server.py; no external files / CDNs - works offline).
# The page is assembled from Python string modules: this one (HTML + CSS), page_js.py (plan view, trace tools, tables),
# page_3d.py (WebGL 3D view), page_ui.py (studio layout), page_draw.py (drawing engine: tools, snaps, typed numbers,
# keyboard), page_cad.py (edit commands), page_lib.py (library), page_ws.py (status bar, palette, menus, layers,
# checks), page_view.py (render layers, camera, section, slice) and page_shell.py (bars, panels, layouts, aliases).
import json

from ..core.tolerances import LIMITS, SCREEN, WORLD
from .page_3d import JS_3D
from .page_cad import JS_CAD
from .page_core import JS_CORE
from .page_draw import JS_DRAW
from .page_js import JS_MAIN
from .page_ui import JS_UI
from .page_lib import JS_LIB
from .page_make import JS_MAKE
from .page_shell import JS_SHELL
from .page_simple import JS_SIMPLE
from .page_smart import JS_SMART
from .page_ar import build as _ar
from .page_view import JS_VIEW
from .page_ws import JS_WS

HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>F&G Drawing Studio</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#f3f5f8;--panel:#fff;--panel2:#f7f9fb;--raised:#eef2f6;--ink:#18212b;--mute:#66768a;--line:#dde3ea;--line2:#c9d2dc;--acc:#0284c7;--acc-s:#e0f2fe;--acc-ink:#fff;
 --warn:#b93a08;--ok:#2b8a3e;--bad:#c92a2a;--okbg:#2b8a3e;--badbg:#c92a2a;--hi:#e0f2fe;--cv:#ffffff;--rail:#f7f9fb;--sh:0 1px 2px rgba(16,24,40,.06),0 2px 6px rgba(16,24,40,.06)}
:root[data-theme=dark]{--bg:#0d1218;--panel:#141a22;--panel2:#11161e;--raised:#1b232e;--ink:#eef2f6;--mute:#93a2b5;--line:#25303f;--line2:#334255;--acc:#0ea5e9;--acc-s:rgba(14,165,233,.16);--acc-ink:#04131d;
 --warn:#fb923c;--ok:#4ade80;--bad:#f87171;--hi:rgba(14,165,233,.14);--cv:#0f151c;--rail:#11161e;--sh:0 1px 2px rgba(0,0,0,.4);color-scheme:dark}
:root[data-theme=blue]{--bg:#081c33;--panel:#0f2a47;--panel2:#0c2440;--raised:#19395c;--ink:#eaf4ff;--mute:#a9c4e0;--line:#1f4468;--line2:#33618f;--acc:#5cc8ff;--acc-s:rgba(92,200,255,.18);--acc-ink:#04203a;
 --warn:#ffb454;--ok:#63e6a0;--bad:#ff8f8f;--hi:rgba(92,200,255,.16);--cv:#0b2b4c;--rail:#0c2440;--sh:0 1px 2px rgba(0,0,0,.4);color-scheme:dark}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13px/1.4 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg)}
::-webkit-scrollbar{width:8px;height:8px}::-webkit-scrollbar-thumb{background:var(--line2);border-radius:4px}::-webkit-scrollbar-track{background:transparent}
svg.i{width:17px;height:17px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;flex:none}
#app{display:grid;grid-template-columns:48px var(--lw,250px) minmax(0,1fr) var(--sw,310px);grid-template-rows:44px minmax(0,1fr) 25px;height:100vh}
#top{grid-column:1/5;display:flex;align-items:center;gap:6px;padding:0 8px;background:var(--panel);border-bottom:1px solid var(--line);min-width:0}
#top>*{flex:none}#top .brand{font-weight:800;font-size:14px;letter-spacing:-.3px;white-space:nowrap;padding:0 4px}#top .brand span{color:var(--acc)}#top .grow{flex:1 1 0}#top .vr{width:1px;height:20px;background:var(--line)}
#top button,#top select{height:30px;white-space:nowrap}#top button:not(.ib){display:inline-flex;align-items:center;gap:6px;padding:0 9px}#top .seg button{height:24px;padding:0 9px}#top select{width:auto;padding:0 4px;font-size:12px}
.pill{border-radius:15px!important;font-size:12px;background:var(--panel2)}#t_file{min-width:0;flex:0 1 auto!important;overflow:hidden}#t_file b{font:600 12px Consolas,monospace;overflow:hidden;text-overflow:ellipsis;max-width:190px}#t_file span{color:var(--mute);font-size:11.5px}
#t_health .sh{display:none}#t_health.e{color:var(--bad);border-color:var(--bad)}#t_health.w{color:var(--warn);border-color:var(--warn)}#t_health.k{color:var(--ok)}#t_undo:disabled,#t_redo:disabled{opacity:.35}
#nav{display:flex;gap:2px;flex-wrap:wrap;padding:8px 0 2px}#nav button{border:0;background:none;color:var(--mute);padding:3px 5px;font-size:11px;display:flex;align-items:center;gap:4px}#nav button.on{color:var(--ink);font-weight:600}
#nav button .n{width:17px;height:17px;border-radius:50%;border:1px solid var(--line2);display:grid;place-items:center;font-size:10px}#nav button.done .n{background:var(--okbg);border-color:var(--okbg);color:#fff}
.ib{border:1px solid transparent;background:none;color:var(--mute);padding:6px;border-radius:7px;display:inline-flex;align-items:center}.ib:hover{background:var(--raised);color:var(--ink)}
#chips{display:flex;gap:4px;overflow-x:auto;min-width:0;flex:1;scrollbar-width:none}#chips::-webkit-scrollbar{display:none}
.chip{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border-radius:6px;font-size:11.5px;background:var(--raised);border:1px solid transparent;cursor:pointer;white-space:nowrap;color:var(--ink)}
.chip i{width:8px;height:8px;border-radius:2px;display:inline-block}.chip b{font:11px Consolas,monospace;color:var(--mute);font-weight:400}.chip.off{opacity:.4}
.tg{padding:3px 9px;border-radius:6px;font-size:11.5px;border:1px solid var(--line);background:var(--panel);cursor:pointer;color:var(--mute);white-space:nowrap}.tg.on{color:var(--ink);background:var(--raised);border-color:var(--line2)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:7px;padding:2px;background:var(--panel);flex:none}
.seg button{border:0;background:none;padding:3px 10px;border-radius:5px;font-size:12px;color:var(--mute)}.seg button.on{background:var(--acc);color:var(--acc-ink);font-weight:600}
#rail{grid-row:2;grid-column:1;background:var(--rail);border-right:1px solid var(--line);display:flex;flex-direction:column;align-items:center;gap:3px;padding:6px 0;overflow:visible;z-index:12}
#rail .rg{position:relative}#rail .rg>button{width:38px;height:36px;padding:0;border:1px solid transparent;background:none;border-radius:8px;display:grid;place-items:center;color:var(--mute)}#rail .rg>button svg.i{width:20px;height:20px}
#rail .rg>button:after{content:"";position:absolute;right:3px;bottom:3px;border:3px solid transparent;border-right-color:currentColor;border-bottom-color:currentColor;opacity:.55}
#rail .rg>button:hover{background:var(--raised);color:var(--ink)}#rail .rg.on>button{background:var(--acc-s);color:var(--acc);border-color:var(--acc)}
.fly{position:absolute;left:43px;top:-6px;display:none;z-index:30;background:var(--panel);border:1px solid var(--line2);border-radius:10px;padding:6px;box-shadow:0 10px 30px rgba(0,0,0,.3);width:252px;max-height:calc(100vh - 90px);overflow:auto}.rg.open .fly{display:block}.fly h5{margin:2px 6px 5px;font:600 11px "Segoe UI";color:var(--mute)}
.fly button{display:flex;align-items:center;gap:9px;width:100%;border:1px solid transparent;background:none;text-align:left;padding:5px 7px;border-radius:7px}.fly button:hover{background:var(--raised)}.fly button.on{background:var(--acc-s);border-color:transparent;color:var(--acc)}.fly button span{flex:1}.fly hr{border:0;border-top:1px solid var(--line);margin:4px}.al{font:10px Consolas,monospace;color:var(--mute);border:1px dashed var(--line2);border-radius:3px;padding:0 3px}
#left{grid-row:2;grid-column:2;background:var(--panel);border-right:1px solid var(--line);display:flex;flex-direction:column;min-height:0;min-width:0;position:relative}#sp_l{position:absolute;right:-3px;top:0;bottom:0;background:none;z-index:6}
.ltabs{display:flex;gap:1px;padding:5px;border-bottom:1px solid var(--line);align-items:center}.ltabs button{flex:1 1 auto;border:0;border-radius:6px;background:none;color:var(--mute);padding:5px 2px;font-size:11.5px;letter-spacing:-.15px;white-space:nowrap}.ltabs button.on{background:var(--raised);color:var(--ink);font-weight:600}.ltabs b{color:var(--warn);font-size:10.5px}.ltabs .ib{flex:none;padding:4px 2px}
.stub{position:absolute;z-index:9;top:50%;writing-mode:vertical-rl;padding:10px 3px;border-radius:0 8px 8px 0;font-size:11px;color:var(--mute)}#lopen{left:0}#sbopen{right:0;border-radius:8px 0 0 8px}
#center{position:relative;grid-row:2;grid-column:3;display:flex;flex-direction:column;min-width:0;min-height:0;background:var(--bg)}
/* a second row of options lies over the plan: the drawing must never move under the cursor */
#ctx:not(.advon) .adv{display:none!important}#ctxadv{padding:3px 8px;color:var(--mute)}#ctx.advon #ctxadv{color:var(--acc)}#ctxw{position:relative;flex:none;z-index:8}#ctx{display:flex;align-items:center;gap:4px 10px;flex-wrap:wrap;padding:5px 12px;background:var(--panel);border-bottom:1px solid var(--line);font-size:12px;min-height:40px}
#ctx .t{font-weight:700;color:var(--acc);white-space:nowrap}#ctx label{display:flex;align-items:center;gap:5px;margin:0;color:var(--mute);white-space:nowrap;font-size:12px}
#ctx select,#ctx input[type=text]{width:auto;padding:3px 6px}#ctx input[type=number]{width:62px;padding:3px 5px}#ctx .grow{flex:1}
#ctx .grp{display:none}#ctx .grp.on{display:contents}#newshape{max-width:118px}#newcls{width:96px!important}#ctx>*{flex:0 1 auto}#ctx .grow{flex:1 1 0}#ctx button{white-space:nowrap}
#main{position:relative;flex:1;min-height:0;display:flex;overflow:hidden}
.vw{position:relative;min-width:0;flex:1;overflow:hidden;background:var(--cv)}#v3{display:none;border-left:1px solid var(--line)}
canvas{display:block;width:100%;height:100%;position:absolute;inset:0}
#cv{cursor:grab}#gl{cursor:grab}
.ovl{position:absolute;z-index:3;background:var(--panel);border:1px solid var(--line);border-radius:8px;box-shadow:var(--sh)}
#guidew{position:absolute;left:10px;right:152px;bottom:10px;z-index:3;display:flex;justify-content:center;pointer-events:none}#guide{position:static;padding:3px 12px;font-size:11.5px;color:var(--mute);border-radius:12px;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}#guide b{color:var(--ink)}#guide:empty{display:none}
#status{display:none;bottom:10px;left:10px;padding:3px 9px;font:11.5px Consolas,monospace;color:var(--mute)}
#zbar{bottom:10px;right:10px;display:flex;gap:2px;padding:3px;align-items:center}
#zbar label{display:flex;align-items:center;gap:4px;margin:0 6px;color:var(--ink);font-size:12px}
#v3bar{bottom:10px;left:50%;transform:translateX(-50%);display:flex;gap:2px;padding:3px}
#v3bar button{border:0;background:none;padding:4px 10px;border-radius:5px;font-size:12px;color:var(--ink)}#v3bar button:hover{background:var(--raised)}
#status:empty{display:none}#v3t{pointer-events:none;top:calc(10px + var(--row2,0px));left:10px;max-width:calc(100% - 135px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:4px 10px;font:11.5px Consolas,monospace;color:var(--mute)}
#north{position:absolute;top:calc(10px + var(--row2,0px));right:12px;z-index:2;color:var(--mute);font:600 11px Consolas;text-align:center;pointer-events:none}
#legend{display:none}
#gz{position:absolute;right:8px;top:8px;left:auto;width:110px;height:110px;inset:calc(6px + var(--row2,0px)) 6px auto auto;z-index:2}
#tip3{display:none;pointer-events:none;padding:3px 8px;font-size:11.5px;white-space:nowrap}
#ctxapply{color:var(--acc);font-weight:600}
.props{padding:10px;border-bottom:1px solid var(--line);background:var(--panel2)}
.props .ph{display:flex;align-items:center;gap:8px;margin-bottom:6px}.props .ph b{font-size:13px}.props .ph .kv{margin-left:auto}
.props .pg{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px}.props .pg.two{grid-template-columns:1fr 1fr}
.props label{margin:0 0 1px;font-size:11px}.props input,.props select{padding:3px 6px}
.props .pa{display:flex;gap:4px;flex-wrap:wrap;margin-top:8px}.props .pa button{padding:3px 8px;font-size:12px}
.props .tip{font-size:11px;color:var(--mute);margin-top:6px}
#popup{position:absolute;display:none;z-index:7;background:var(--panel);border:1px solid var(--line2);border-radius:8px;padding:9px;box-shadow:0 6px 20px rgba(0,0,0,.22);max-width:340px}
#cvp{position:absolute;display:none;left:10px;top:calc(10px + var(--row2,0px));z-index:7;width:268px;background:var(--panel);border:1px solid var(--acc);border-radius:10px;padding:10px;box-shadow:0 8px 24px rgba(0,0,0,.2);font-size:12px}#cvp .pg{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:6px}#cvp label{margin:0 0 1px;font-size:11px}#cvp .pa{display:flex;gap:4px;flex-wrap:wrap;margin-top:8px}#cvp .pa button{padding:3px 8px}
#popup .t{font-weight:600;margin-bottom:4px}#popup button{margin:3px 3px 0 0}
#bottom{position:relative;background:var(--panel);border-top:1px solid var(--line);display:flex;flex-direction:column;min-height:0;height:250px;flex:none}
#bottom.min{height:34px}#bottom.min .bulk,#bottom.min .tw{display:none}
.tabs{display:flex;gap:2px;padding:0 8px;border-bottom:1px solid var(--line);align-items:stretch;min-height:33px}
.tabs button{border:0;border-bottom:2px solid transparent;border-radius:0;background:none;color:var(--mute);padding:6px 11px}.tabs button.on{color:var(--ink);border-bottom-color:var(--acc);font-weight:600}
.tabs .grow{flex:1}
.bulk{display:flex;gap:5px;align-items:center;padding:5px 8px;border-bottom:1px solid var(--line);flex-wrap:wrap;font-size:12px}
.bulk input,.bulk select{width:auto}.bulk input[type=number]{width:64px}.bulk .sep{width:1px;height:18px;background:var(--line)}
.tw{overflow:auto;flex:1;min-height:0}
table{border-collapse:collapse;width:100%;font-size:12px}
th,td{border-bottom:1px solid var(--line);padding:2px 5px;text-align:left;white-space:nowrap}
th{position:sticky;top:0;background:var(--panel2);z-index:1;font-weight:600;color:var(--mute)}
td input[type=number]{width:66px}td input[type=text]{width:110px}td select{width:auto}td input[type=color]{width:26px;height:18px;padding:0;border:none;background:none}
tr.hov td,.tr.hov{background:rgba(245,159,0,.16)}tr.sel td{background:var(--hi)}tr.off td{color:var(--mute);opacity:.7}tr.cand td{background:rgba(156,54,181,.08)}
#side{grid-row:2;grid-column:4;background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
#stabs{display:flex;gap:4px;padding:8px;border-bottom:1px solid var(--line)}
#stabs button{flex:1;border:0;border-radius:7px;background:none;color:var(--mute);padding:6px;font-weight:500}#stabs button.on{background:var(--raised);color:var(--ink);font-weight:600}
.sp{flex:1;min-height:0;overflow:auto;padding:6px 10px 30px;display:none}.sp.on{display:block}
#sp_items{padding:0}
.lhd{padding:8px 10px;display:flex;flex-direction:column;gap:6px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--panel);z-index:1}
.li{display:flex;align-items:center;gap:8px;padding:6px 10px;border-bottom:1px solid var(--line);cursor:pointer}
.li:hover{background:var(--panel2)}.li.sel{background:var(--hi)}.li.off{opacity:.5}
.li .d{width:9px;height:9px;border-radius:50%;flex:none}.li .nm{font-weight:600;font-size:12.5px}.li .sub{color:var(--mute);font-size:11px}
.li .z{margin-left:auto;font:11px Consolas,monospace;color:var(--mute);white-space:nowrap}
.li .ib{padding:3px}
.step{border:1px solid var(--line);border-radius:8px;margin:7px 0;background:var(--panel)}
.step>.hd{padding:8px 10px;font-weight:600;cursor:pointer;user-select:none;display:flex;align-items:center;gap:7px}
.step>.hd .n{display:inline-grid;place-items:center;min-width:20px;height:20px;border-radius:50%;background:var(--raised);color:var(--mute);font-size:11px;border:1px solid var(--line2)}
.step.done>.hd .n{background:var(--okbg);color:#fff;border-color:var(--okbg)}.step.open>.hd .n{background:var(--acc);color:var(--acc-ink);border-color:var(--acc)}
.step>.hd .st{margin-left:auto;font-weight:400;font-size:11px;color:var(--mute)}
.step>.bd{display:none;padding:2px 10px 10px}.step.open>.bd{display:block}.step.open{border-color:var(--acc)}
label{display:block;color:var(--mute);font-size:12px;margin:6px 0 2px}
input[type=text],input[type=number],input:not([type]),select{width:100%;padding:5px 7px;border:1px solid var(--line);border-radius:6px;font:inherit;background:var(--panel);color:var(--ink)}
input:focus,select:focus{outline:2px solid var(--acc-s);border-color:var(--acc)}
input[type=number]{padding:4px 5px}
button{font:inherit;padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:var(--panel);cursor:pointer;color:var(--ink)}
button:hover{border-color:var(--line2)}button.p,button.b{background:var(--acc);color:var(--acc-ink);border-color:var(--acc);font-weight:600}
button.on{background:var(--acc-s);border-color:var(--acc);color:var(--acc);font-weight:600}
button:disabled{opacity:.45;cursor:default}
.row{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.row>*{flex:1;min-width:0}.row>button{flex:0 0 auto}
.kv{font-size:12px;color:var(--mute)}.kv b{color:var(--ink)}
.hint{font-size:12px;color:var(--mute);margin:4px 0}
.ar{direction:rtl;text-align:right;font-size:12.5px;color:var(--ink);background:var(--raised);border-radius:6px;padding:6px 8px;margin:4px 0}
.big{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:6px 0}
.big button{padding:7px 6px;text-align:left;line-height:1.2}.big button small{display:block;color:var(--mute);font-weight:400;font-size:11px}
kbd{display:inline-block;border:1px solid var(--line2);border-bottom-width:2px;border-radius:3px;padding:0 4px;font:10.5px Consolas,monospace;background:var(--panel2);color:var(--mute)}
.badge{display:inline-block;padding:1px 6px;border-radius:9px;font-size:11px;color:#fff}.ok{background:var(--okbg)}.bad{background:var(--badbg)}
#toast{position:fixed;left:50%;transform:translateX(-50%);top:92px;pointer-events:none;max-width:520px;background:#1c2633;color:#fff;padding:9px 14px;border-radius:8px;display:none;white-space:pre-wrap;z-index:30;border:1px solid rgba(14,165,233,.4);box-shadow:0 8px 24px rgba(0,0,0,.25)}
#toast.err{background:var(--badbg);border-color:var(--badbg)}
.layers td:first-child{max-width:140px;overflow:hidden;text-overflow:ellipsis}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px}
a{color:var(--acc)}
#closed{display:none;position:fixed;inset:0;background:#0d1218;color:#fff;z-index:40;align-items:center;justify-content:center;font-size:18px;text-align:center}
#hud{position:absolute;display:none;z-index:8;gap:5px;align-items:center;background:var(--panel);border:1px solid var(--acc);border-radius:8px;padding:4px 7px;box-shadow:0 4px 14px rgba(0,0,0,.18);pointer-events:none}#hud label{display:flex;gap:3px;align-items:center;margin:0;font-size:11px;white-space:nowrap}#hud input{width:64px;padding:1px 4px;font:12px Consolas,monospace}#hud input.lock{border-color:var(--ok);background:var(--acc-s)}input.bad{border-color:var(--bad)!important;outline:2px solid var(--bad)}
.mdl{position:fixed;inset:0;display:none;z-index:50;background:rgba(10,15,22,.35);justify-content:center;align-items:flex-start;padding-top:12vh}.dlgb,.palb{background:var(--panel);border:1px solid var(--line2);border-radius:12px;box-shadow:0 16px 50px rgba(0,0,0,.35);padding:14px;width:min(380px,92vw)}.dlgb.wide{width:min(860px,94vw)}.dlgb .two{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
.palb{width:min(520px,92vw);padding:8px}#pall{max-height:50vh;overflow:auto;margin-top:6px}#pall button,#cmenu button{display:flex;justify-content:space-between;gap:14px;width:100%;border:0;background:none;text-align:left;padding:6px 9px;border-radius:6px}#pall button.on,#pall button:hover,#cmenu button:hover{background:var(--acc-s)}
#cmenu{position:fixed;display:none;z-index:45;min-width:210px;max-height:86vh;overflow:auto;background:var(--panel);border:1px solid var(--line2);border-radius:9px;padding:5px;box-shadow:0 10px 30px rgba(0,0,0,.28);font-size:12.5px}#cmenu hr{border:0;border-top:1px solid var(--line);margin:4px 0}#cmenu .mh{padding:4px 9px;font-weight:600;color:var(--mute);max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.keys{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;font-size:12.5px;margin:8px 0;max-height:62vh;overflow:auto}.keys h4,#sp_checks h4{margin:8px 0 5px}.keys div div{margin:3px 0}
#sbar{grid-column:1/5;grid-row:3;display:flex;align-items:center;gap:9px;padding:0 10px;background:var(--panel);border-top:1px solid var(--line);font:11.5px Consolas,monospace;white-space:nowrap;overflow:hidden}#sbar .dim{color:var(--mute)}#sbar .grow{flex:1}#sbar .st{font-weight:700;color:var(--acc);min-width:56px}#sbar button{padding:1px 6px;font:10.5px "Segoe UI";color:var(--mute)}#sbar button.on{color:var(--acc)}#sbar button.w{color:var(--warn);font-weight:700}#sbar label{display:flex;gap:4px;align-items:center;margin:0;font-size:11px}#sbar select{padding:0 3px;width:auto;max-width:130px;font-size:11px}.bad2{color:var(--bad);font-weight:700}
.ly{display:flex;align-items:center;gap:5px;padding:3px 8px;border-bottom:1px solid var(--line);font-size:12px}.ly.off .nm{opacity:.45}.ly i{width:10px;height:10px;border-radius:3px;flex:none}.ly .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ly .z{font:10.5px Consolas;color:var(--mute)}.ly .ib{padding:2px 4px;font-size:11px}.ly select{width:88px;padding:1px 3px}.rng{display:flex;align-items:center;gap:8px;margin:0}.rng input{flex:1}
#sp_layers{padding:0}#sp_lib{padding:0}.ar2{color:var(--mute);font-size:11px;font-weight:400}.lcat{border-bottom:1px solid var(--line)}.lch{display:flex;width:100%;gap:8px;align-items:center;border:0;background:none;padding:8px 12px;font-weight:600;font-size:12.5px;text-align:start}.lch .ar2{margin-left:auto}.lch b{font:11px Consolas,monospace;color:var(--mute)}.lch:hover{background:var(--raised)}.lcb{padding:2px 10px 10px}.lgr{display:grid;grid-template-columns:1fr 1fr;gap:5px}.lgr button,.lp>button:first-child{display:flex;flex-direction:column;align-items:flex-start;gap:1px;padding:6px 8px;text-align:start;white-space:normal;line-height:1.25;font-size:12px;min-width:0}.lgr small,.lp small{color:var(--mute);font-size:11px}.lgr button.on,.lp button.on{border-color:var(--acc);background:var(--acc-s)}.lp{display:flex;gap:4px;margin-bottom:4px}.lp>button:first-child{flex:1}.lpa{margin:6px 0 4px;flex-wrap:wrap}.lh{margin:10px 0 5px;font-size:12px}.ops .op{display:flex;gap:3px;align-items:center;margin:3px 0;font-size:11px;color:var(--mute)}.ops .op input{width:44px;min-width:0;padding:2px 4px}.ops .op select{width:auto;padding:2px 3px}.seg2{gap:3px}.seg2 button{flex:1;padding:3px 4px;font-size:11.5px}.seg2 button.on{border-color:var(--acc);color:var(--acc)}.props input.bad{border-color:var(--bad)}#sp_leaks{padding:0}.ck{border:1px solid var(--line);border-left:3px solid var(--line2);border-radius:7px;padding:7px 9px;margin:6px 0;font-size:12px}.ck b{display:block}.ck button{margin:5px 5px 0 0;padding:2px 8px}.ck.w{border-left-color:var(--warn)}.ck.b{border-left-color:var(--bad)}.ck.ok{border-left-color:var(--ok);background:none}.ck details{overflow-wrap:anywhere}
.bx{font:11.5px Consolas,monospace;color:var(--ink);margin-top:3px;user-select:text}
#errb{position:fixed;top:0;left:0;right:0;z-index:60;display:none;gap:10px;align-items:center;padding:8px 14px;background:var(--badbg);color:#fff}#errb span{flex:1}#prog{position:fixed;inset:0;z-index:55;display:none;align-items:center;justify-content:center;background:rgba(10,15,22,.4)}#prog>div{background:var(--panel);border-radius:12px;padding:18px 22px;width:min(420px,90vw)}#prog .bar{height:8px;background:var(--raised);border-radius:4px;margin-top:10px;overflow:hidden}#progb{height:100%;background:var(--acc);transition:width .25s}
.spx{width:5px;cursor:col-resize;flex:none;background:var(--line);touch-action:none}.spx:hover,#sp_y:hover{background:var(--acc)}#sp_x{position:absolute;left:-3px;top:0;bottom:0;background:none;z-index:4}#sp_y{height:4px;cursor:row-resize;background:var(--line);flex:none;touch-action:none}#side{position:relative;min-width:0}
#ov3{pointer-events:none;z-index:1}canvas{touch-action:none}#stabs{padding:6px!important;gap:2px!important}#stabs button{padding:5px 2px;font-size:12px;white-space:nowrap}#stabs b{color:var(--warn)}

/* ---- left panel: tree, proposals ---- */
#sp_model,#sp_prop,#sp_box{padding:0}.tg0{display:flex;align-items:center;gap:5px;padding:5px 8px;background:var(--panel2);border-bottom:1px solid var(--line);font-weight:600;font-size:12px;cursor:pointer;position:sticky;top:0}.tg0 .n{color:var(--mute);font:11px Consolas,monospace;font-weight:400}.tg0 span.nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tr{display:flex;align-items:center;gap:6px;padding:3px 6px 3px 18px;border-bottom:1px solid var(--line);font-size:12px;cursor:pointer}.tr:hover{background:var(--panel2)}.tr.sel{background:var(--hi)}.tr .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tr .z{font:10.5px Consolas,monospace;color:var(--mute);white-space:nowrap}.tr i,.tg0 i{width:9px;height:9px;border-radius:3px;flex:none}.tr.off .nm{opacity:.45;text-decoration:line-through}.tr.hid .nm{opacity:.4}
.tr .ib,.tg0 .ib{padding:2px;opacity:.45}.tr:hover .ib,.tg0:hover .ib,.tr .ib.on,.tg0 .ib.on{opacity:1}.tr .ib.on,.tg0 .ib.on{color:var(--acc)}.tr svg.i,.tg0 svg.i{width:14px;height:14px}.drop{outline:2px solid var(--acc);outline-offset:-2px}
#chips{flex-wrap:wrap;overflow:visible!important}#chips .chip{padding:1px 6px;font-size:11px}.pills{display:flex;gap:4px;flex-wrap:wrap}.pills button{padding:2px 8px;border-radius:12px;font-size:11.5px}
.cf{display:inline-block;min-width:34px;text-align:center;border-radius:9px;padding:0 5px;font-size:10.5px;font-weight:700;background:var(--raised)}.cf.h{color:var(--ok)}.cf.m{color:var(--warn)}.cf.l{color:var(--bad)}.pr{padding:6px 9px;border-bottom:1px solid var(--line);font-size:12px;cursor:pointer}.pr:hover{background:var(--panel2)}.pr.sel{background:var(--hi)}.pr .l1{display:flex;align-items:center;gap:6px}.pr .l1 b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.pr small{color:var(--mute);display:block}.pr .pa{display:flex;gap:4px;margin-top:4px}.pr .pa button{padding:1px 8px;font-size:11.5px}
input.mixed::placeholder{color:var(--warn);font-style:italic;opacity:1}.bxt td{user-select:text;font:11.5px Consolas,monospace}.bxt th{position:static}
.ly .ib:not(.on):not([data-la=eye]){display:none}.ly:hover .ib{display:inline-flex!important}.ly .z{min-width:0}.ly select{width:74px;font-size:11px;padding:1px 2px}.ly .ib svg.i{width:13px;height:13px}
/* ---- drawer ---- */
.tabs button{flex:none}.tabs input[type=text]{flex:0 1 150px;min-width:60px;width:150px;height:24px;align-self:center}#ctxsel{display:none}.idle #lstack{display:none!important}.tabs .ib{align-self:center;font-size:12px}#th th[data-s]{cursor:pointer}#th th[data-s]:hover{color:var(--ink)}#bottom .lv{font-size:11px;font-weight:700}
/* ---- overlays ---- */
#selbar{position:absolute;display:none;z-index:6;background:var(--panel);border:1px solid var(--line2);border-radius:10px;padding:3px;box-shadow:0 6px 18px rgba(0,0,0,.25);gap:1px;align-items:center}#selbar button{border:0;background:none;padding:5px;border-radius:7px;color:var(--ink);display:inline-flex;align-items:center;gap:4px;font-size:11.5px}#selbar button:hover{background:var(--acc-s);color:var(--acc)}#selbar .y{color:var(--ok)}#selbar .x{color:var(--bad)}#selbar .vr{width:1px;height:18px;background:var(--line);margin:0 2px}
#abar{position:absolute;display:none;z-index:9;left:50%;bottom:44px;transform:translateX(-50%);background:var(--panel);border:1px solid var(--acc);border-radius:9px;padding:5px 12px;font:13px Consolas,monospace;box-shadow:0 6px 18px rgba(0,0,0,.25);gap:12px;align-items:center;white-space:nowrap}#abar b{color:var(--acc);letter-spacing:1px}#abar span{color:var(--mute);font-size:11.5px}
#g_sel{display:none!important}#pickf{width:104px}#picksh{width:70px}#selhow{width:132px}#bottom{container-type:inline-size}@container (max-width:860px){#bottom .tabs button{padding:6px 5px;font-size:12px}#bottom .tabs .lb{display:none}}@container (max-width:720px){#bottom .tabs button{padding:6px 3.5px;font-size:11px}#bottom .tabs input[type=text]{min-width:44px;width:70px}}.tabs button{white-space:nowrap}#bottom{min-width:0}#bottom.min .ib:not(#tbtog),#bottom.min #dq{display:none}.elv #v3bar .p3{display:none}
#zsl{position:absolute;right:10px;top:50%;transform:translateY(-50%);z-index:5;display:none;flex-direction:column;align-items:center;gap:6px;width:74px;padding:6px 4px;background:var(--panel);border:1px solid var(--line2);border-radius:10px;box-shadow:var(--sh);font:10.5px Consolas,monospace}#zsl.on{display:flex}#zs_tr{position:relative;width:62px;height:min(230px,34vh);cursor:pointer;touch-action:none}#zs_tr:before{content:"";position:absolute;left:12px;top:0;bottom:0;width:4px;border-radius:2px;background:var(--line2)}#zs_band{position:absolute;left:12px;width:4px;background:var(--acc);cursor:grab}#zs_band:after{content:"";position:absolute;inset:0 -9px}.zt{position:absolute;left:5px;width:18px;height:10px;margin-top:-5px;background:var(--acc);border-radius:4px;cursor:ns-resize}.zt b{position:absolute;left:22px;top:-3px;font-weight:600;color:var(--ink);background:var(--panel)}#zs_lv i{position:absolute;left:8px;width:12px;height:1px;background:var(--mute)}#zs_t{display:none}#zsl button{padding:1px 6px;font-size:11px}
#elbar{position:absolute;top:calc(40px + var(--row2,0px));left:10px;z-index:4;display:none;gap:3px;align-items:center;padding:3px 6px;background:var(--panel);border:1px solid var(--line);border-radius:8px;box-shadow:var(--sh);flex-wrap:wrap;max-width:calc(100% - 132px)}#elbar button{padding:2px 9px}#elbar label{display:flex;gap:4px;align-items:center;margin:0 4px;color:var(--ink)}#elbar input[type=range]{width:120px}
#occleg{position:absolute;left:10px;top:calc(8px + var(--row2,0px));z-index:3;display:none;gap:9px;padding:3px 9px;font-size:11px}#occleg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px}
#empty{position:absolute;inset:0;z-index:4;display:none;place-items:center;pointer-events:none}#empty>div{pointer-events:auto;width:min(480px,86%);background:var(--panel);border:2px dashed var(--line2);border-radius:16px;padding:26px;text-align:center;box-shadow:var(--sh)}#empty h2{font-size:17px;margin:8px 0 4px}#empty p{color:var(--mute);margin:4px 0 14px}#empty .row{justify-content:center}#empty .row>*{flex:0 0 auto}.dragdxf #empty>div,.dragdxf #dropv{border-color:var(--acc);background:var(--acc-s)}#dropv{position:absolute;inset:14px;z-index:20;display:none;place-items:center;border:3px dashed var(--acc);border-radius:16px;font-size:18px;font-weight:600;color:var(--ink);pointer-events:none;backdrop-filter:blur(2px)}.dragdxf #dropv{display:grid}
.uqh{font-weight:600;margin:12px 0 2px}.uql{margin:6px 0}.uq{display:flex;gap:14px;align-items:center;padding:8px 10px;border:1px solid var(--line2);border-radius:8px;margin:4px 0;cursor:pointer}.uq:has(input:checked){border-color:var(--acc);box-shadow:0 0 0 1px var(--acc) inset}.uq input{width:auto;margin:0}.uq span:nth-child(2){min-width:150px}.uq span{white-space:nowrap}#ntf{position:fixed;right:14px;bottom:36px;z-index:48;display:flex;flex-direction:column;gap:8px;width:min(390px,92vw);pointer-events:none}.nt{pointer-events:auto;background:var(--panel);border:1px solid var(--line2);border-left:4px solid var(--acc);border-radius:9px;padding:9px 11px;box-shadow:0 8px 26px rgba(0,0,0,.28);font-size:12.5px;overflow-wrap:anywhere}.nt.w{border-left-color:var(--warn)}.nt.e{border-left-color:var(--bad)}.nt.k{border-left-color:var(--ok)}.nt .pa{display:flex;gap:6px;margin-top:7px;flex-wrap:wrap}.nt .pa button{padding:3px 10px}.nt .cl{float:right;border:0;background:none;padding:0 2px;color:var(--mute)}
#pop{position:fixed;display:none;z-index:44;width:330px;background:var(--panel);border:1px solid var(--line2);border-radius:11px;padding:12px;box-shadow:0 12px 34px rgba(0,0,0,.3);font-size:12.5px}#pop table td{white-space:normal;border:0;padding:2px 4px;vertical-align:top}#pop td:first-child{color:var(--mute);white-space:nowrap}
.cic{color:var(--acc)}.lp>button .cic,.lgr .cic{display:block;margin-bottom:2px}.lgr button[draggable],.lp button[draggable]{cursor:grab}
#sbar button.dim2{opacity:.6}.xd{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--ok)}.xd.d{background:var(--warn)}
#left[hidden],#side[hidden]{display:none}
@media (max-width:1720px){#top .lb2,#t_org{display:none}}
@media (max-width:1560px){#top .lb,#bottom .lb{display:none}#t_health .sh{display:inline}#sb_w{display:none}#sbar.w2 #sb_w{display:inline}#sbar.w2 #sb_xyz{display:none}#t_file b{max-width:130px}}
@media (max-width:1400px){.tabs button{padding:6px 7px;font-size:12px}.tabs input[type=text]{width:110px}#top{gap:4px}#top .seg button{padding:0 7px}#top .vr{display:none}#sbar{gap:6px}#sb_plw,#sb_cnt .lb3{display:none}#ctxapply{display:none}}
@media (max-width:1180px){#top .brand,#t_lay{display:none}#t_file b{max-width:80px}#sb_la,#sb_fps{display:none}}
</style></head><body>
<div id="app">
<header id="top"><div class="brand">F&amp;G <span>Studio</span></div>
 <button id="t_open" onclick="fileMenu(this)" title="Open a drawing: Browse, drop a DXF on the window, or continue a saved session"><svg class="i" viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5M4 20h16"/></svg><span class="lb">Import DXF</span></button>
 <button id="t_file" class="pill" onclick="framePop(this)" title="Units, origin and study window of this drawing"><b id="hdrfile">no drawing</b><span id="vunits"></span><span id="t_org"></span></button>
 <span class="vr"></span>
 <button class="ib" id="t_undo" onclick="undo()" title="Undo (Ctrl+Z)"><svg class="i" viewBox="0 0 24 24"><path d="M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3"/></svg></button><button class="ib" id="t_redo" onclick="redo()" title="Redo (Ctrl+Y)"><svg class="i" viewBox="0 0 24 24"><path d="M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3"/></svg></button><button class="ib" id="t_hist" onclick="histMenu(this)" title="History: go back several steps at once"><svg class="i" viewBox="0 0 24 24"><path d="M12 7v5l3 2M4 12a8 8 0 1 0 2.5-5.800M4 4v4h4"/></svg></button>
 <span class="vr"></span>
 <div class="seg"><button id="vt2" class="on" onclick="setView('2d')" title="Plan only">2D Plan</button><button id="vts" onclick="setView('split')" title="Plan and 3D side by side">Split</button><button id="vt3" onclick="setView('3d')" title="3D only">3D Orbit</button><button id="vte" onclick="setView('elev')" title="Plan with an elevation or a section beside it">Elevation</button></div>
 <select id="t_disp" title="How the model is shown"></select>
 <button class="ib" id="t_show" onclick="showMenu(this)" title="Show / hide: texts, excluded items, grid, colours"><svg class="i" viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6"/></svg></button>
 <span class="grow"></span>
 <button id="t_health" class="pill k" onclick="sideTab('checks')" title="Checks of the drawing, the model and the zones. Click for the Doctor">&#10003;</button>
 <button id="t_cmd" onclick="palette()" title="All commands (Ctrl+K)"><svg class="i" viewBox="0 0 24 24"><path d="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M20 20l-4-4"/></svg><span class="lb2">Search commands</span><kbd>Ctrl K</kbd></button>
 <select id="t_lay" title="Layout of the panels"></select>
 <button class="ib" id="t_theme" onclick="themeMenu(this)" title="Theme: Dark CAD, Light Paper, Blueprint"><svg class="i" viewBox="0 0 24 24"><path d="M21 12.800A9 9 0 1 1 11.200 3a7 7 0 0 0 9.800 9.800z"/></svg></button><button class="ib" onclick="shortcutsHelp()" title="Keyboard shortcuts and aliases (?)"><b>?</b></button>
 <button id="tostudy" style="display:none" onclick="toStudy()" title="Copy equipment, pipes, valves, solids, zones and leak sources into the study (Plant)">&#8680;<span class="lb">Send to study</span></button>
 <button class="p" id="t_exp" onclick="expMenu(this)" title="Detect3D package: DXF 2D + 3D, Excel, CSV, picture"><svg class="i" viewBox="0 0 24 24"><path d="M12 15V3M7 8l5-5 5 5M4 20h16"/></svg>Export <i class="xd" id="t_xd" title=""></i></button>
 <button class="x ib" onclick="closeTool()" title="Save the session and stop the local tool"><svg class="i" viewBox="0 0 24 24"><path d="M12 2v10M18.400 6.600a9 9 0 1 1-12.800 0"/></svg></button>
 <span style="display:none"><input type="checkbox" id="showtx" checked><input type="checkbox" id="showex" checked><button id="tg_tx"></button><button id="tg_ex"></button><button id="tg_tb"></button></span>
</header>
<nav id="rail"></nav>
<aside id="left"><div class="ltabs"><button id="sb_layers" onclick="sideTab('layers')">Layers</button><button id="sb_model" onclick="sideTab('model')">Model</button><button id="sb_prop" onclick="sideTab('prop')">Proposals <b id="sc_prop"></b></button><button id="sb_checks" onclick="sideTab('checks')">Doctor <b id="sc_checks"></b></button><button class="ib" onclick="leftW(0);savePref()" title="Hide this panel">&#10094;</button></div>
<div class="sp" id="sp_layers"></div><div class="sp" id="sp_model"><div class="lhd"><input type="text" id="lq" placeholder="Search name, class, layer, size…"><div class="row"><select id="tby" title="group the tree by"><option value="cat">by category</option><option value="deck">by deck / level</option><option value="zone">by parent zone</option></select><select id="lf" title="filter"><option value="">any state</option><option value="bad">with a problem</option><option value="ex">excluded</option><option value="open">see-through</option><option value="lock">locked</option><option value="hid">hidden</option></select></div><div id="chips"></div><div class="kv" id="counts"></div></div><div id="tree"></div></div>
<div class="sp" id="sp_prop"></div><div class="sp" id="sp_checks"></div><div class="spx" id="sp_l"></div></aside>
<section id="center">
 <div id="ctxw"><div id="ctx">
  <span class="t" id="ctxt">Pan</span>
  <div class="grp" id="g_surf">
   <label class="adv">Shape <select id="newshape" title="how the traced outline becomes 3D"><option value="prism">Extrusion</option><option value="vcyl">Vertical cylinder</option><option value="hcyl">Horizontal cylinder</option><option value="sphere">Sphere</option><option value="riser">Riser (vertical pipe)</option></select></label>
   <label>Class <input id="newcls" list="clslist" onchange="clsDefaults()" placeholder="auto" title="auto = the tool decides from the drawing: what is drawn there, its layer, and the same shapes you already have. Any class can be chosen here, and changed afterwards." style="width:120px"></label><datalist id="clslist"></datalist>
   <label>Z0 (m) <input type="number" step="0.05" id="newz0" value="0"></label>
   <label>Height (m) <input type="number" step="0.05" id="newh" value="2.5"></label>
   <span class="seg2" id="arcseg" style="display:none"><button data-arc="l" title="straight side (L)">Line</button><button data-arc="a" title="arc side (A)">Arc</button></span><label class="adv" id="lstack" title="drawn inside another surface -> sits on top of it (a pit -> hole in it)"><input type="checkbox" id="autorel" checked> stack</label>
   <label class="adv" id="lwalkfollow" title="Walk edge: after a click on a line end / intersection, follow the line by itself up to the next branch"><input type="checkbox" id="walkfollow" checked> follow lines</label>
  </div>
  <div class="grp" id="g_pipe">
   <label>Size <select id="newnps"></select></label>
   <label>CL Z (m) <input type="number" step="0.01" id="newcl" value="1.0"></label>
   <label title="A new pipe takes its level from the pipe, fitting or equipment it touches. CL Z is used when it touches nothing. A level typed just before drawing always wins."><input type="checkbox" id="autocl" checked> auto level</label>
   <label id="lautofit" title="A click on a pipe (Smart pick, Trace pipe) also makes the valves, flanges and reducers drawn on it. Off = the pipe alone."><input type="checkbox" id="autofit" checked> with fittings</label>
   <label class="adv">Elbows <select id="newbend"><option value="0">sharp</option><option value="1">R 1D</option><option value="1.5" selected>R 1.5D</option><option value="3">R 3D</option><option value="5">R 5D</option></select></label>
   <label class="adv" id="lclz2" title="the pipe slopes evenly from CL Z to this level (empty = level pipe)">Z end <input type="text" id="newcl2" placeholder="level" style="width:62px"></label><label class="adv" id="lnewod" title="outside diameter, when it is not a standard size">OD <input type="text" id="newod" placeholder="by size" style="width:66px"></label><label class="adv" id="lnewins" title="insulation thickness in mm; it is added to the outside diameter">Insul. mm <input type="text" id="newins" placeholder="0" style="width:44px"></label>
   <label class="adv" id="lgapleaks" title="A gap in the pipe where no fitting is recognised becomes a leak proposal"><input type="checkbox" id="gapleaks" checked> leaks at open gaps</label>
   <label class="adv" id="lzdwg" title="Pipes drawn in 3D take their height, slope and risers from the drawing. A line drawn at Z = 0 uses CL Z. Untick to use CL Z for every pipe."><input type="checkbox" id="zdwg" checked> Z from drawing</label>
  </div>
  <div class="grp" id="g_opt"></div>
  <div class="grp" id="g_pick"><label title="what a click / a drag can select">Selects <select id="pickf"><option value="all">everything</option><option value="dxf">raw DXF lines</option><option value="conf">confirmed items</option><option value="cand">pending (auto-detected)</option><option value="surf">surfaces only</option><option value="pipe">pipes only</option><option value="ref">guide lines only</option><option value="leak">leaks only</option><option value="zone">zones only</option><option value="lock">everything + locked</option></select></label><label title="how a drag / clicks select"><select id="picksh"><option value="box">box</option><option value="lasso">lasso</option><option value="poly">polygon (inside)</option><option value="polyx">polygon (touching)</option><option value="fence">fence line</option></select></label><label title="what counts as selected by a drag"><select id="selhow"><option value="">→ inside, ← touching</option><option value="in">inside only (window)</option><option value="cross">touching (crossing)</option></select></label><label title="a click takes everything that is connected to the line or pipe"><input type="checkbox" id="selrun"> connected run</label></div>
  <div class="grp" id="g_sel">
   <button onclick="setMode('move')">Move <kbd>M</kbd></button><button onclick="setMode('copy')">Copy</button><button onclick="setMode('rotate')">Rotate <kbd>O</kbd></button><button onclick="setMode('mirror')">Mirror</button><button onclick="arraySel()">Array</button><button onclick="setMode('offset')">Offset <kbd>Y</kbd></button><button onclick="delSel()">Delete</button><button onclick="itemMenu(mouse||[0,0],{clientX:this.getBoundingClientRect().left,clientY:this.getBoundingClientRect().bottom+4},[...sel][0])">More…</button>
  </div>
  <button id="ctxadv" onclick="advToggle()" title="more options of this tool">⋯ options</button><span class="grow"></span><span class="kv" id="ctxapply" title="Changing Shape / Class / Z0 / Height / Size / CL above changes the selected item(s) too"></span><span class="kv" id="ctxsel"></span><button id="ctxdone" onclick="setMode('select')">Done <kbd>Esc</kbd></button>
 </div></div>
 <main id="main">
  <div class="vw" id="v2"><canvas id="cvu"></canvas><canvas id="cvi"></canvas><canvas id="cv"></canvas>
   <div id="guidew"><div id="guide" class="ovl">Open a DXF to start.</div></div><div id="north">N<br>&#8593;</div>
   <div id="status" class="ovl">X - · Y - m</div>
   <div id="zbar" class="ovl"><span style="display:none"><input type="checkbox" id="snap" checked><input type="checkbox" id="ortho"></span><button class="ib" id="zsb" title="Z slice: work on one deck, hide what is above and below">Z</button>
    <button class="ib" onclick="zoomBy(1.4)" title="Zoom in"><svg class="i" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5M8 11h6M11 8v6"/></svg></button>
    <button class="ib" onclick="zoomBy(1/1.4)" title="Zoom out"><svg class="i" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5M8 11h6"/></svg></button>
    <button class="ib" onclick="fit()" title="Fit (F)"><svg class="i" viewBox="0 0 24 24"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg></button></div>
   <div id="legend"></div>
  </div>
  <div class="spx" id="sp_v" style="display:none"></div>
  <div class="vw" id="v3"><canvas id="gl"></canvas><canvas id="ov3"></canvas><canvas id="gz" width="110" height="110"></canvas><div id="tip3" class="ovl"></div><div id="v3t" class="ovl">3D obstructions · orbit · click to inspect</div>
   <div id="elbar"></div>
   <div id="v3bar" class="ovl"><button class="p3" onclick="camPreset('iso')" title="Isometric direction">Iso</button><button class="p3" onclick="camPreset('top')">Top</button><button onclick="camPreset('fit')" title="Fit (F)">Fit</button><button class="p3" id="b_orth" onclick="setOrtho(!PREF.orthoc)" title="Perspective / parallel projection"></button><label style="display:flex;gap:4px;align-items:center;margin:0 6px;font-size:12px;color:var(--ink)"><input type="checkbox" id="edges3" checked onchange="gl3dDraw()"> Edges</label></div></div>
 <div id="occleg" class="ovl"></div><div id="selbar"></div><div id="abar"></div>
 <div id="zsl"><b>Z slice</b><div id="zs_tr"><div id="zs_lv"></div><div id="zs_band"></div><div class="zt" id="zs_hi"><b>0</b></div><div class="zt" id="zs_lo"><b>0</b></div></div><div id="zs_t"></div><button id="zs_d" title="choose a deck">Deck ▾</button><button onclick="zsToggle(false)" title="show every level again">Off</button></div>
 <div id="empty"></div><div id="dropv">Drop the DXF here to open it</div><button id="lopen" class="stub" style="display:none" onclick="leftW(250);savePref()">Layers · Model · Doctor</button><button id="sbopen" class="stub" style="display:none" onclick="sideW(310);resize();savePref()">Properties · Zones · Library</button>
 <div id="hud"></div><div id="popup"></div><div id="cvp"></div>
 </main>
<div id="sp_y"></div>
<section id="bottom" class="min">
 <div class="tabs"><button id="tb_surf" class="on" onclick="tab('surf')">CAD Creation</button><button id="tb_box" onclick="tab('box')">Box Point 1/2</button><button id="tb_pipe" onclick="tab('pipe')">Piping &amp; Valves</button><button id="tb_leak" onclick="tab('leak')">Leak Sources</button><button id="tb_cand" onclick="tab('cand')">Proposals</button><button id="tb_log" onclick="tab('log')">Activity log</button>
  <span class="grow"></span><input type="text" id="dq" placeholder="Search the table…"><button class="ib" id="dcol" title="Choose the columns"><svg class="i" viewBox="0 0 24 24"><path d="M4 5h16v14H4zM9 5v14M15 5v14"/></svg> <span class="lb">Columns</span> ▾</button><button class="ib" id="dcopy" title="Copy the table for Excel (tab separated) or as CSV"><svg class="i" viewBox="0 0 24 24"><path d="M9 9h11v11H9zM5 15H4V4h11v1"/></svg> <span class="lb">Copy</span> ▾</button><button class="ib" onclick="toggleTable()" title="Show / hide the table" id="tbtog">&#9650;</button></div>
 <div class="bulk" id="bulk"></div>
 <div class="tw"><table><thead id="th"></thead><tbody id="tb"></tbody></table></div>
</section>
</section>
<aside id="side"><div class="spx" id="sp_x"></div><div id="stabs"><button id="sb_items" class="on" onclick="sideTab('items')">Properties</button><button id="sb_box" onclick="sideTab('box')" title="Box Point 1 / 2 and CAD Creation numbers of the selection">Box Pt</button><button id="sb_leaks" onclick="sideTab('leaks')" title="Occlusion, zones, null zones, leak sources">F&amp;G</button><button id="sb_lib" onclick="sideTab('lib')" title="Presets and the whole library">Presets</button><button id="sb_steps" onclick="sideTab('steps')" title="Open, units, window, export: step by step">Setup</button></div>
<div class="sp on" id="sp_items"><div id="props"></div><div id="noprops"></div></div><div class="sp" id="sp_box"></div><div class="sp" id="sp_leaks"></div><div class="sp" id="sp_lib"></div><div class="sp" id="sp_steps"><nav id="nav"></nav>
 <div class="step open" id="st1"><div class="hd" onclick="openStep(1)"><span class="n">1</span>Open drawing<span class="st" id="st1s"></span></div><div class="bd">
  <div class="ar">افتح ملف DXF أو DWG من الجهاز (المسار كامل) أو ارفعه، أو كمّل جلسة محفوظة.</div>
  <label>DXF or DWG file on this PC (full path)</label>
  <div class="row"><input type="text" id="path" placeholder="C:\Projects\Plant\Plot_plan.dxf"><button onclick="browseDxf()" title="Choose the drawing on this PC">Browse…</button><button class="p" onclick="openPath()">Open</button></div>
  <label>or upload</label><input type="file" id="upl" accept=".dxf,.dwg" onchange="upload(this)">
  <div id="info" class="kv" style="margin-top:6px"></div>
  <label>or continue a saved session (JSON path)</label><div class="row"><input type="text" id="sesspath"><button onclick="loadSession()">Load</button></div>
  <p class="hint">A DWG is opened through the AutoCAD or the free ODA File Converter of this PC. The session is saved automatically.</p>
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
  <button class="p" onclick="sideTab('layers')">Open the layer manager</button>
 </div></div>

 <div class="step" id="st4"><div class="hd" onclick="openStep(4)"><span class="n">4</span>Surfaces (trace) &#9733;<span class="st" id="st4s"></span></div><div class="bd">
  <div class="ar">ارسم كل سطح: انقر جوّه المساحة، أو اتتبّع الحافة، أو اختار خط مقفول. كل سطح له بداية <b>Z0</b> وارتفاع. لو رسمته جوّه سطح تاني هيتحط فوقه تلقائياً.</div>
  <div class="big">
   <button data-m="pick" onclick="setMode('pick')"><b>Pick inside</b><small>click in an area <kbd>P</kbd></small></button>
   <button data-m="walk" onclick="setMode('walk')"><b>Walk edge</b><small>click the corners <kbd>W</kbd></small></button>
   <button data-m="entity" onclick="setMode('entity')"><b>Closed entity</b><small>polyline / circle <kbd>E</kbd></small></button>
   <button data-m="box" onclick="setMode('box')"><b>Rectangle</b><small>drag or type <kbd>R</kbd></small></button>
   <button data-m="poly" onclick="setMode('poly')"><b>Polygon</b><small>corners or freehand <kbd>G</kbd></small></button>
   <button data-m="circle" onclick="setMode('circle')"><b>Circle / vessel</b><small>cylinder, sphere <kbd>C</kbd></small></button>
   <button data-m="wall" onclick="setMode('wall')"><b>Wall</b><small>with thickness <kbd>B</kbd></small></button>
   <button data-m="split" onclick="setMode('split')"><b>Split</b><small>cut a surface in two <kbd>S</kbd></small></button>
   <button data-m="level" onclick="setMode('level')"><b>Level from text</b><small>EL / TOS / H= <kbd>N</kbd></small></button>
  </div>
  <p class="hint">Shape, class, Z0 and height of new items: in the strip above the plan. The shape is fitted to the traced outline: a cylinder / sphere takes the outline's width as its diameter; a horizontal cylinder lies along the long side. Change it later in the table (shape column).</p>
  <details style="margin-top:6px"><summary class="kv">Trace tolerances</summary>
   <div class="row"><div><label>Snap (mm)</label><input type="number" id="tsnap" step="1" min="0.1"></div><div><label>Close gaps up to (mm)</label><input type="number" id="tgap" step="5" min="0"></div><button onclick="saveTol()" style="margin-top:18px">Apply</button></div>
   <label style="display:flex;gap:6px;align-items:center;color:var(--ink)"><input type="checkbox" id="tpipe" checked onchange="saveTol()"> pipes do not cut areas (Pick inside)</label>
   <div class="kv" id="gstats"></div>
  </details>
  <details style="margin-top:6px"><summary class="kv">Suggest (optional automatic proposals)</summary>
   <p class="hint">Runs the automatic recogniser. Its results appear as <b>candidates</b> (purple, not exported) in the Proposals panel - accept the good ones. Your traced surfaces are kept.</p>
   <div class="row"><div><label>Default pipe CL (m)</label><input type="number" step="0.05" id="df_pipe_cl_z"></div><div><label>Min vessel r (m)</label><input type="number" step="0.05" id="df_min_vessel_r"></div></div>
   <div class="row" style="margin-top:6px"><button onclick="suggestRun()">Suggest</button></div><div id="recsum" class="kv"></div>
  </details>
 </div></div>

 <div class="step" id="st5"><div class="hd" onclick="openStep(5)"><span class="n">5</span>Piping, valves &amp; leaks<span class="st" id="st5s"></span></div><div class="bd">
  <div class="ar"><b>Trace pipe</b>: انقر مرة واحدة على أي خط في الماسورة وهي هتتتبع لوحدها كل المسار بالأكواع والمحابس لحد آخرها. <b>Route</b>: ارسم أي مسار بنفسك (أفقي ورأسي). المقاس والقطر بيتقروا من الرسمة.</div>
  <div class="big">
   <button data-m="tpipe" onclick="setMode('tpipe')"><b>Trace pipe</b><small>one click, follows elbows <kbd>T</kbd></small></button>
   <button data-m="route" onclick="setMode('route')"><b>Route</b><small>any path, risers <kbd>Q</kbd></small></button>
   <button data-m="cline" onclick="setMode('cline')"><b>Centre line</b><small>single-line pipe <kbd>K</kbd></small></button>
   <button data-m="pipe2e" onclick="setMode('pipe2e')"><b>Pipe by edges</b><small>click both edge lines</small></button>
   <button data-m="valve" onclick="setMode('valve')"><b>Valve</b><small>click on a pipe</small></button>
   <button data-m="leak" onclick="setMode('leak')"><b>Leak source</b><small>click on a pipe</small></button>
  </div>
  <p class="hint">Size, CL elevation and elbow radius of new pipes: in the strip above the plan.</p>
  <p class="hint">Vertical legs: in Route press <kbd>Z</kbd>, type the level, <kbd>Enter</kbd>. Risers drawn as circles: Shape = "Vertical pipe / riser" + Closed entity. Several pipes / a rack = select them and <b>Group</b> (<kbd>Ctrl+G</kbd>).</p>
  <p class="hint">Z from a drawing text: select pipes, then <b>Level from text</b> and click the text (CL EL / B.O.P / T.O.P).</p>
 </div></div>

 <div class="step" id="st6"><div class="hd" onclick="openStep(6)"><span class="n">6</span>Check in 3D<span class="st" id="st6s"></span></div><div class="bd">
  <div class="ar">شوف الموديل 3D: لف بالزرار الشمال، حرّك بالزرار اليمين، وزوم بالعجلة. النقر على مجسم بيحدد صفه في الجدول.</div>
  <div class="row"><button class="b" onclick="setView('split')">2D + 3D side by side</button><button onclick="setView('3d')">3D only</button></div>
  <div class="kv" id="warns" style="margin-top:6px"></div>
 </div></div>

 <div class="step" id="st7"><div class="hd" onclick="openStep(7)"><span class="n">7</span>Export<span class="st" id="st7s"></span></div><div class="bd">
  <label>Output folder</label><div class="row" style="flex-wrap:nowrap"><input type="text" id="outdir" style="flex:1;min-width:0"><button onclick="browseOut()">Browse…</button></div>
  <div class="row" style="margin-top:6px"><button class="p" onclick="doExport()">Export 2D + 3D…</button><button onclick="doExport(true)">Export to this folder</button></div>
  <div id="expopt" style="margin-top:8px"></div><div id="exp" style="margin-top:8px"></div>
  <p class="hint">2D local DXF, 3D obstructions DXF (3DFACE), Detect3D items xlsx (CAD Creation boxes, a "use 3D DXF import" list, leak sources), CSV, overlay PNG, session JSON. Candidates and excluded items are not exported.</p>
 </div></div>
</div></aside>
<footer id="sbar"></footer>
</div>
<div id="ntf"></div><div id="pop"></div><div id="cmenu"></div><div id="dlg" class="mdl"></div><div id="pal" class="mdl"></div>
<div id="prog"><div><span id="progt"></span><div class="bar"><div id="progb"></div></div><button id="progx" style="display:none;margin-top:12px" onclick="progStop()">Cancel</button></div></div>
<div id="errb"><span id="errt"></span><button onclick="reportState()">Copy details</button><button onclick="location.reload()">Reload</button><button onclick="this.parentElement.style.display='none'">Close</button></div>
<div id="toast"></div>
<div id="closed"><div>The tool is closed and your work is saved.<br><span style="font-size:13px;color:#c7ced6">You can close this browser tab.</span></div></div>
<script>
/*JS_TOL*/
/*JS_CORE*/
/*JS_MAIN*/
/*JS_3D*/
/*JS_UI*/
/*JS_DRAW*/
/*JS_CAD*/
/*JS_LIB*/
/*JS_WS*/
/*JS_VIEW*/
/*JS_SMART*/
/*JS_SHELL*/
/*JS_MAKE*/
/*JS_SIMPLE*/
/*JS_AR*/
</script></body></html>
"""

PAGE = HTML.replace("/*JS_CORE*/", JS_CORE.replace("if(typeof module!=='undefined') module.exports=FGCore;", "")) \
    .replace("/*JS_TOL*/", "const TOL_SRV=" + json.dumps({"world": WORLD, "screen": SCREEN, "limits": LIMITS}) + ";") \
    .replace("/*JS_CAD*/", JS_CAD).replace("/*JS_LIB*/", JS_LIB).replace("/*JS_MAIN*/", JS_MAIN).replace("/*JS_3D*/", JS_3D).replace("/*JS_UI*/", JS_UI) \
    .replace("/*JS_DRAW*/", JS_DRAW).replace("/*JS_WS*/", JS_WS).replace("/*JS_VIEW*/", JS_VIEW).replace("/*JS_SMART*/", JS_SMART).replace("/*JS_SHELL*/", JS_SHELL).replace("/*JS_MAKE*/", JS_MAKE).replace("/*JS_SIMPLE*/", JS_SIMPLE).replace("/*JS_AR*/", _ar())
