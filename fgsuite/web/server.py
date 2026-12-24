"""Local web server for the DXF -> Detect3D converter.

    python -m fgsuite.web [--port 8765] [--workdir DIR] [--no-browser] [drawing.dxf]
    FG_Mapping_Suite.exe --web [...]

Binds to 127.0.0.1 only (nothing leaves the PC). Standard library only (no new dependencies).
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ..core import assets as AS
from ..core import cad_convert as K
from ..core import levels as LV
from ..core import progress as PG
from .page import PAGE
from .app_page import APP_PAGE
from . import geo_api as GA
from . import smart_api as SA
from ..core import dwg as DW
from ..core import smart as SM
from ..core import walk as WK
from .. import __version__
from . import study as SY


class State:
    def __init__(self, workdir: str):
        self.workdir = os.path.abspath(workdir)
        os.makedirs(self.workdir, exist_ok=True)
        self.s: K.Session | None = None
        self.out_dir = ""
        self.last_export = None
        self.lock = threading.Lock()
        self.graphs = {}         # purpose -> (key, PlanarGraph, build seconds)
        self.server = None
        self.study = SY.Study(self.workdir)
        self.study.drawing_state = self
        self.pending = ""
        self.progress = {"pct": 100, "msg": ""}  # of the drawing being opened (read by /api/progress)
        self.stop = False        # Cancel was pressed: the long step ends at its next report
        self.export_sig = ""
        self.last_ping = time.time()
        self.app_mode = False    # launched as the desktop app: exit when the window has been closed for a while
        self.url = ""
        self.rev = 1             # goes up with every change of the drawing: the page then knows if its copy is still the one here
        self._disk = threading.Condition()
        self._todo, self._busy, self._disk_error = {}, False, None

    # ------------------------------------------------------------------ trace graphs (cached)
    def trace_graph(self, build=True, purpose="faces"):
        """faces: for "pick inside" (no annotation / piping); snap: every visible line (walk, pipes, chains);
        path: the same with the small gaps closed (magnetic outline)."""
        s = self.s
        df = s.d()
        key = K.trace_key(s, df.trace_snap, df.trace_gap, "snap" if purpose == "path" else purpose)
        g = self.graphs.get(purpose)
        if g and g[0] == key:
            return g[1]
        if not build:
            return None
        t = time.time()
        gr = (self.trace_graph(purpose="snap").with_gaps_closed() if purpose == "path" else
              K.build_trace_graph(s, df.trace_snap, df.trace_gap, purpose))
        self.graphs[purpose] = (key, gr, round(time.time() - t, 3))
        return gr

    def graph_info(self):
        g = self.trace_graph()
        self.trace_graph(purpose="snap")
        self.trace_graph(purpose="path")
        return {"stats": g.stats(), "build_s": round(self.graphs["faces"][2] + self.graphs["snap"][2] + self.graphs["path"][2], 3),
                "closures": g.closure_segments(), "snap": self.s.d().trace_snap, "gap": self.s.d().trace_gap,
                "ignore_piping": self.s.d().trace_ignore_piping >= 0.5}

    # ------------------------------------------------------------------ views
    def item_json(self, it: K.Item) -> dict:
        d = asdict(it)
        d["fp"] = [[round(x, 3), round(y, 3)] for x, y in it.footprint()]
        if it.kind == "asset":        # what the page draws: outline + symbol lines, moved along until the next save
            shp, why = AS.safe_shape(it)
            d["fpx"] = {"fp": d["fp"], "sym": [[[round(q[0], 3), round(q[1], 3)] for q in ln] for ln in shp.symbol] if shp else [],
                        "n": len(shp.leaks) if shp else 0, "err": why}
        return d

    @staticmethod
    def leak_json(k) -> dict:
        return {**asdict(k), "status": K.leak_state(k)}

    def summary(self) -> dict:
        s = self.s
        if s is None:
            return {"open": False, "workdir": self.workdir, "roles_all": K.ROLES, "role_help": K.ROLE_HELP}
        return {"open": True, "workdir": self.workdir, "out_dir": self.export_to(), "last_folder": self.study.out_folder, "name": s.name, "source": s.source,
                "info": s.info, "settings": s.settings, "roles": s.roles, "defaults": s.defaults,
                "roles_all": K.ROLES, "role_help": K.ROLE_HELP, "units_all": list(K.C.UNITS),
                "items": [self.item_json(it) for it in s.items], "leaks": [self.leak_json(l) for l in s.leaks],
                "zones": s.zones, "bridges": s.bridges, "last_export": self.last_export, "classes": K.SURFACE_CLASSES, "modes": K.MODES,
                "levels": s.levels, "scale": s.cad_settings().transform().scale, "locked": s.locked, "issues": K.all_issues(s),
                "export_stale": bool(self.last_export) and self.export_sig != K.signature(s),
                "mode_help": K.MODE_HELP, "cls_color": K.CLS_COLOR, "kinds": K.KINDS, "kind_help": K.KIND_HELP,
                "zone_issues": K.zone_issues(s), "export": s.options(), "version": TOOL_VERSION, "rev": self.rev}

    def take_edits(self, d: dict) -> dict:
        """Only what was edited in the page: ``items`` replace or extend what is here, ``order`` = the ids of all. The answer
        holds only the items that are different now. A page that has not seen the latest state here is asked for all."""
        s = self.s
        have = {i.id: i for i in s.items}
        new = {str(x.get("id", "")): K.Item.from_dict(x) for x in d.get("items", [])}
        order = d.get("order") or []
        if d.get("base") != self.rev or len(have) != len(s.items) or len(set(order)) != len(order) or any(i not in new and i not in have for i in order):
            return {"resend": True}
        s.items = [new[i] if i in new else have[i] for i in order]
        old = {i.id: asdict(i) for i in s.items if i.id not in new and (i.parent or i.mode != "solid")}
        self.take_rest(d)
        warn = K.resolve_relations(s)
        self.autosave()
        return {"delta": True, "rev": self.rev, "items": [self.item_json(i) for i in s.items if i.id in new or i.id in old and asdict(i) != old[i.id]],
                "leaks": [self.leak_json(k) for k in s.leaks], "zones": s.zones, "issues": K.all_issues(s), "zone_issues": K.zone_issues(s),
                "export_stale": bool(self.last_export) and self.export_sig != K.signature(s), "warnings": warn}

    def take_rest(self, d: dict):
        """What travels with the items: one request = one saved state (undo restores everything together)."""
        s = self.s
        if "leaks" in d:
            s.leaks = [K.Leak(**{k: v for k, v in x.items() if k in K.Leak.__dataclass_fields__}) for x in d["leaks"]]
        if "zones" in d:
            s.zones = d["zones"]
        if "levels" in d:
            s.levels = d["levels"]
        if "bridges" in d:
            s.bridges = [[float(v) for v in b] for b in d["bridges"]]

    def export_to(self):
        """Folder of the export files: the one the user chose for this drawing. The session file that brings the work back
        stays in the work folder, so choosing a folder never loses it."""
        d = str((self.s.info if self.s else {}).get("export_dir") or "")
        if d and os.path.isdir(d):
            self.study.folders.add(d)
            return d
        return self.out_dir

    def readable(self, p: str) -> bool:
        """A file that the suite wrote, or that lies in one of its folders."""
        roots = [self.workdir, os.path.abspath(self.out_dir or self.workdir), *self.study.folders,
                 os.path.dirname(os.path.abspath(self.study.out_path("x")))]
        return any(p.startswith(r + os.sep) or p == r for r in roots) and os.path.isfile(p)

    def make_dwg(self, files, asked=False) -> dict:
        """A DWG beside each of these DXF files. It takes some seconds, so nothing else waits for it."""
        src = os.path.normcase(os.path.splitext(self.s.source)[0]) if self.s else None
        r = DW.beside([p for p in (os.path.abspath(str(f)) for f in files)
                       if self.readable(p) and os.path.normcase(os.path.splitext(p)[0]) != src], asked)      # never over the user's own drawing
        e = self.last_export
        if e and set(files) & set((e.get("files") or {}).values()):
            self.last_export = {**e, "dwg": r["files"]}
            with self.lock:
                if self.s and isinstance(self.s.info.get("last_export"), dict):      # shown again after a restart; not an edit, so no new revision
                    self.s.info["last_export"]["dwg"] = r["files"]
                    self.autosave(edit=False)
        return r

    def default_out(self):
        return os.path.join(self.workdir, (self.s.name if self.s else "drawing") + "_Detect3D")

    # ------------------------------------------------------------------ actions
    def close_drawing(self, then: str = ""):
        """Put the drawing away (its session is saved on disk after every change); ``then`` opens when the tool is shown."""
        self.flush()
        self.s, self.graphs, self.last_export, self.export_sig, self.pending = None, {}, None, "", then

    def ready(self):
        """The open session; the drawing of a study that was just opened is read on the first need."""
        if self.s is None and self.pending and os.path.exists(self.pending):
            src, self.pending = self.pending, ""
            try:
                self.open(src)
            except Exception:  # noqa: BLE001 - moved or damaged file: the tool stays empty
                self.s = None
        return self.s

    def report(self, pct, msg=""):
        """Progress of the long step that runs now; ends it when Cancel was pressed."""
        if self.stop:
            raise PG.Stopped
        self.progress = {"pct": min(99, round(pct)), "msg": msg, "can_stop": True}

    def long(self, work):
        """``work()`` with progress and Cancel; None = cancelled, nothing was changed."""
        self.stop = False
        try:
            with PG.to(self.report):
                return work()
        except PG.Stopped:
            return None
        finally:
            self.stop, self.progress = False, {"pct": 100, "msg": ""}

    def open(self, path: str):
        self.flush()
        self.pending = ""
        self.rev += 1
        self.progress = {"pct": 1, "msg": "starting"}
        try:
            self.s = K.open_drawing(path, lambda pct, msg="": self.progress.update(pct=pct, msg=msg))
        finally:
            self.progress = {"pct": 100, "msg": ""}
        self.graphs = {}
        self.out_dir = self.default_out()
        self.last_export = None
        sess = os.path.join(self.out_dir, f"{self.s.name}_session.json")
        if os.path.exists(sess):  # continue where the user stopped
            try:
                old = K.Session.load(sess)
                a, b = (os.path.splitext(os.path.normcase(os.path.abspath(p))) for p in (old.source, self.s.source))
                if a[0] == b[0] and {a[1], b[1]} <= {".dxf", ".dwg"}:      # the DWG and the DXF of one drawing are the same work
                    old.source = old.settings["source"] = self.s.source
                    keep = {k: old.info[k] for k in ("export_sig", "last_export", "export_dir", "asked") if k in old.info}
                    old.info = {**self.s.info, **keep}
                    self.s = old
                    self.recall_export()
            except Exception:  # noqa: BLE001
                pass

    def recall_export(self):
        """The last export of this session, so that files older than the model are still reported after a restart."""
        r = self.s.info.get("last_export")
        ok = isinstance(r, dict) and all(os.path.exists(p) for p in (r.get("files") or {"": ""}).values())
        self.last_export = {**r, "dwg": [f for f in r.get("dwg") or [] if os.path.isfile(f)]} if ok else None
        self.export_sig = self.s.info.get("export_sig", "") if ok else ""

    def autosave(self, edit=True):
        """After every change. The file is written beside the work, so a slow disk or a virus scanner never holds up the drawing."""
        if not self.s:
            return
        self.rev += edit
        data = self.s.to_json()
        with self._disk:
            e, self._disk_error = self._disk_error, None
            self._todo[os.path.join(self.out_dir, f"{self.s.name}_session.json")] = data
            if not self._busy:
                self._busy = True
                threading.Thread(target=self._write, daemon=True).start()
        if e:
            raise e

    def _write(self):
        while True:
            with self._disk:
                if not self._todo:
                    self._busy = False
                    self._disk.notify_all()
                    return
                path, data = self._todo.popitem()
            for again in (.2, .6, None):         # a virus scanner or a synchronised folder may hold the file for a moment
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    K.Session.write(path, data)
                    break
                except Exception as e:  # noqa: BLE001 - said with the next heartbeat of the page or the next change
                    if again is None:
                        self._disk_error = e
                    else:
                        time.sleep(again)

    def flush(self, wait=20.0):
        """Until everything is on the disk."""
        with self._disk:
            self._disk.wait_for(lambda: not self._busy, wait)


def make_handler(st: State):
    class H(BaseHTTPRequestHandler):
        server_version = "FGConverter/1.0"
        protocol_version = "HTTP/1.1"        # the page keeps its connections: no new one for every request
        disable_nagle_algorithm = True       # and an answer never waits for the acknowledgement of its first part
        wbufsize = -1
        timeout = 120

        def log_message(self, fmt, *args):  # quiet
            pass

        # -------------------------------------------------------------- io
        def _send(self, code, body: bytes, ctype="application/json; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, default=str).encode("utf8"))

        def _body(self) -> bytes:
            n, self._left = self._left, 0
            return self.rfile.read(n) if n else b""

        def parse_request(self):
            ok = super().parse_request()
            try:
                self._left = max(0, int(self.headers.get("Content-Length", "0") or 0)) if ok else 0
            except ValueError:
                self._left, self.close_connection = 0, True
            return ok

        def handle_one_request(self):
            self._left = 0
            try:
                super().handle_one_request()
            except ConnectionError:          # the page was closed or reloaded while the answer was on its way
                self.close_connection = True
            if self._left:                   # an answer that did not need the body: what is left must not be read as a request
                self.close_connection = True

        def _need(self):
            if st.ready() is None:
                raise ValueError("Open a DXF first.")
            return st.s

        # -------------------------------------------------------------- routes
        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path in ("/", "/index.html", "/app"):
                    return self._send(200, APP_PAGE.encode("utf8"), "text/html; charset=utf-8")
                if u.path == "/draw":
                    return self._send(200, PAGE.encode("utf8"), "text/html; charset=utf-8")
                if u.path == "/api/version":
                    return self._json({"version": TOOL_VERSION, "pid": os.getpid(), "workdir": st.workdir})
                if u.path.startswith("/study/"):
                    return self._study("GET", u.path, {})
                if u.path == "/favicon.ico":
                    return self._send(204, b"", "image/x-icon")
                if u.path == "/api/progress":
                    return self._json(st.progress)
                if u.path == "/api/state":
                    st.ready()
                    return self._json(st.summary())
                if u.path == "/api/geometry":
                    return self._json(K.viewer_geometry(self._need(), hidden="all" in q))
                if u.path == "/api/texts":
                    return self._json({"texts": K.local_texts(self._need(), hidden="all" in q)})
                if u.path == "/api/mesh":
                    with st.lock:
                        return self._json(K.mesh_json(self._need()))
                if u.path == "/api/registry":
                    return self._json(GA.handle(st, u.path, {}))
                if u.path == "/api/box":  # the rows of one item exactly as in the exported Excel
                    with st.lock:
                        s = self._need()
                        if "id" not in q:  # the whole table, every row with its item
                            out = []
                            for it in s.items:
                                if it.include and not it.candidate:
                                    a, b = K.item_rows(s, it)
                                    out += [[it.id, *r] for r in a + b]
                            return self._json({"rows": out})
                        it = next((i for i in s.items if i.id == q["id"][0]), None)
                        rows, d3 = K.item_rows(s, it) if it else ([], [])
                    return self._json({"rows": rows + d3})
                if u.path == "/api/dwg":
                    return self._json({"by": DW.available(), "ask": DW.on_request(), "log": DW.last_log() if q.get("log") else ""})
                if u.path == "/api/file":
                    p = os.path.abspath(q.get("path", [""])[0])
                    if not st.readable(p):
                        return self._json({"error": "file not available"}, 404)
                    with open(p, "rb") as fh:
                        data = fh.read()
                    ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
                    disp = "inline" if ctype.startswith("image/") else "attachment"
                    return self._send(200, data, ctype, {"Content-Disposition": f'{disp}; filename="{os.path.basename(p)}"'})
                return self._json({"error": "not found"}, 404)
            except Exception as e:  # noqa: BLE001
                return self._json({**_say(e), "trace": traceback.format_exc()[-1500:]}, 400)

        def _study(self, method, path, d):
            try:
                out = SY.handle(st.study, st, method, path, d)
            except KeyError:
                return self._json({"error": "not found"}, 404)
            except Exception as e:  # noqa: BLE001
                return self._json({**_say(e), "trace": traceback.format_exc()[-1500:]}, 400)
            return self._json(out)

        def do_POST(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            st.last_ping = time.time()
            if u.path.startswith("/study/"):
                try:
                    d = json.loads(self._body() or b"{}")
                except ValueError:
                    return self._json({"error": "bad JSON"}, 400)
                return self._study("POST", u.path, d)
            if u.path == "/api/ping":
                e, st._disk_error = st._disk_error, None
                return self._json({"ok": True, "version": TOOL_VERSION, **({"unsaved": _say(e)} if e else {})})
            try:
                if u.path == "/api/trace/snap":  # frequent (mouse move): no lock, cached graph only
                    d = json.loads(self._body() or b"{}")
                    g = st.trace_graph(build=False, purpose="snap") if st.s else None
                    if g is None:
                        return self._json({"snap": None, "ready": False})
                    last = d.get("last")
                    return self._json({"snap": g.snap_point(float(d["x"]), float(d["y"]), float(d["r"]),
                                                            tuple(last) if last else None,
                                                            tuple(d.get("kinds") or K.SG.SNAP_KINDS)), "ready": True})
                if u.path == "/api/cancel":      # no lock: the step that is to stop holds it
                    st.stop = True
                    return self._json({"ok": True})
                if u.path == "/api/dwg":
                    d = json.loads(self._body() or b"{}")
                    return self._json(st.make_dwg(d.get("files") or [], bool(d.get("asked"))))
                if u.path in GA.FAST:
                    return self._json(GA.handle(st, u.path, json.loads(self._body() or b"{}")))
                if u.path == "/api/shutdown":
                    with st.lock:
                        st.autosave()
                    st.study.autosave()
                    st.flush()
                    self.close_connection = True
                    _release_lock(st)
                    self._json({"ok": True, "message": "Closed. You can close this browser tab."})
                    if st.server is not None:
                        threading.Thread(target=st.server.shutdown, daemon=True).start()
                    return None
                with st.lock:
                    if u.path == "/api/upload":
                        name = os.path.basename(q.get("name", ["drawing.dxf"])[0]) or "drawing.dxf"
                        if not name.lower().endswith((".dxf", ".dwg")):
                            raise ValueError("Only DXF and DWG drawings can be opened.")
                        up = os.path.join(st.workdir, "uploads")
                        os.makedirs(up, exist_ok=True)
                        p = os.path.join(up, name)
                        with open(p, "wb") as fh:
                            fh.write(self._body())
                        st.open(p)
                        return self._json(st.summary())
                    d = json.loads(self._body() or b"{}")
                    if u.path in GA.ROUTES:
                        return self._json(GA.handle(st, u.path, d))
                    if u.path == "/api/open":
                        p = d.get("path", "").strip().strip('"')
                        if not os.path.isfile(p):
                            raise ValueError(f"File not found: {p}")
                        st.open(p)
                        return self._json(st.summary())
                    s = self._need()
                    if u.path == "/api/settings":
                        if "units" in d and d["units"] != s.settings.get("units"):
                            K.set_units(s, d["units"])
                        if "rot_deg" in d and float(d["rot_deg"]) != float(s.settings.get("rot_deg", 0)):
                            K.set_rotation(s, float(d["rot_deg"]))
                        if d.get("asked"):         # the engineer answered: unit and angle of the drawing
                            s.info["asked"] = True
                        if "roles" in d:
                            s.roles.update({k: v for k, v in d["roles"].items() if v in K.ROLES})
                        if "locked" in d:
                            s.locked = [str(x) for x in d["locked"]]
                        if "defaults" in d:
                            s.defaults.update({k: float(v) for k, v in d["defaults"].items()})
                        if d.get("out_dir"):
                            s.info["export_dir"] = st.study.set_out_folder(d["out_dir"])
                        if d.get("name"):
                            s.name = d["name"]
                    elif u.path == "/api/window":
                        if d.get("clear"):
                            s.settings["window"] = []
                        else:
                            K.set_window_local(s, d["x0"], d["y0"], d["x1"], d["y1"])
                    elif u.path == "/api/origin":
                        K.set_origin_local(s, float(d["x"]), float(d["y"]))
                    elif u.path == "/api/trace/build":
                        return self._json(st.graph_info())
                    elif u.path == "/api/trace/pick":
                        g = st.trace_graph()
                        t = time.time()
                        r = g.pick(float(d["x"]), float(d["y"]))
                        return self._json({"face": r, "ms": round((time.time() - t) * 1000, 1)})
                    elif u.path == "/api/trace/chains":
                        g = st.trace_graph(purpose="snap")
                        a, b = d["a"], d["b"]
                        return self._json({"chains": g.chains(a[0], a[1], b[0], b[1], float(d.get("r", 0) or 0) or None,
                                                             avoid=d.get("avoid"))})
                    elif u.path == "/api/trace/pipe_edges":
                        g = st.trace_graph(purpose="snap")
                        r = WK.pipe_between(g, d["p1"], d["p2"], float(d["r"]))
                        if "od" in r and d.get("levels", True):
                            p3 = LV.of_path(LV.of_session(s), r["path"], r["od"], d["p1"], s.items)
                            if p3:
                                r.update(path=p3, **LV.span(p3))
                        if "od" in r:
                            od, nps = K.P._match_od(r["od"])
                            r["nps"] = nps or f"OD {r['od'] * 1000:.0f} mm"
                            r["od_nps"] = od or r["od"]
                        return self._json({"pipe": r})
                    elif u.path == "/api/trace/pipe":
                        g = st.trace_graph(purpose="snap")
                        r = SM.pipe_near(g, float(d["x"]), float(d["y"]), float(d["r"]))
                        raw = {**r, "path": [tuple(p[:2]) for p in r.get("path", [])], "layer": ""}
                        if "od" in r and d.get("levels", True):
                            p3 = LV.of_path(LV.of_session(s), r["path"], r["od"], (float(d["x"]), float(d["y"])), s.items)
                            if p3:
                                r.update(path=p3, length=round(K.SH.path_length(p3), 3), **LV.span(p3))
                                for q in r["gaps"]:
                                    q["z"] = LV.z_at(p3, q["x"], q["y"])
                        if "od" in r:
                            od, nps = K.P._match_od(r["od"])
                            r["nps"] = nps or f"OD {r['od'] * 1000:.0f} mm"
                            r["od_nps"] = od or r["od"]
                            r["same"] = SM.same_pipe(s.items, r["path"], r["od_nps"])
                            if d.get("fits") and not r["same"]:   # the valves, flanges and reducers drawn on it
                                p3 = [p if len(p) > 2 else [*p, 0.0] for p in r["path"]]
                                made, r["gaps"], r["fits_say"] = SA._with_fittings(st, d, K.Item("~", "run", "pipe", "~", od=r["od_nps"], path=p3), raw)
                                r["fits"] = [st.item_json(m) for m in made]
                        return self._json({"pipe": r})
                    elif u.path == "/api/trace/centreline":
                        r = LV.follow(LV.of_session(s), float(d["x"]), float(d["y"]), float(d["r"]), s.d().trace_snap,
                                      s.items) if d.get("levels", True) and d.get("through_tees", True) else None
                        if r:
                            return self._json({"line": r})
                        g = st.trace_graph(purpose="snap")
                        return self._json({"line": K.SH.centreline_chain(g, float(d["x"]), float(d["y"]), float(d["r"]),
                                                                          bool(d.get("through_tees", True)))})
                    elif u.path == "/api/fit":
                        return self._json({"item": K.SH.fit_shape([tuple(p) for p in d["pts"]], d["shape"],
                                                                  float(d["z0"]), float(d["h"]))})
                    elif u.path == "/api/items/convert":
                        ids = set(d.get("ids", []))
                        for it in s.items:
                            if it.id in ids and it.kind in ("prism", "vcyl", "sphere", "run"):
                                K.convert_item(it, d["shape"])
                        K.resolve_relations(s)
                    elif u.path == "/api/trace/entity":
                        return self._json({"entity": K.pick_entity(s, float(d["x"]), float(d["y"]), float(d["r"]))})
                    elif u.path == "/api/text_at":
                        return self._json({"hit": K.text_at(s, float(d["x"]), float(d["y"]), float(d["r"]))})
                    elif u.path == "/api/trace/split":
                        it = next((i for i in s.items if i.id == d["id"]), None)
                        if it is None or it.kind != "prism":
                            raise ValueError("Select one surface to split.")
                        GA.EO.run(s, "split", [it.id], {"path": [d["a"], d["b"]]})
                    elif u.path == "/api/suggest":
                        a = d.get("area")
                        res = st.long(lambda: K.suggest(s, [float(v) for v in a] if a else None))
                        if res is None:
                            return self._json({"cancelled": True})
                        st.autosave()
                        out = st.summary()
                        out["recognition"] = res
                        return self._json(out)
                    elif u.path == "/api/recognise":
                        res = K.recognise(s, st.trace_graph(purpose="snap"))
                        st.autosave()
                        out = st.summary()
                        out["recognition"] = res
                        return self._json(out)
                    elif u.path == "/api/mesh":   # only the solids the page does not have yet
                        return self._json(K.mesh_json(s, d.get("have")))
                    elif u.path == "/api/items" and d.get("delta"):
                        return self._json(st.take_edits(d))
                    elif u.path == "/api/items":
                        s.items = [K.Item.from_dict(x) for x in d.get("items", [])]
                        st.take_rest(d)
                        warn = K.resolve_relations(s)
                        st.autosave()
                        out = st.summary()
                        out["warnings"] = warn
                        return self._json(out)
                    elif u.path == "/api/leaks":
                        s.leaks = [K.Leak(**{k: v for k, v in x.items() if k in K.Leak.__dataclass_fields__})
                                   for x in d.get("leaks", [])]
                    elif u.path == "/api/zones":
                        s.zones = d.get("zones", [])
                    elif u.path == "/api/levels":
                        s.levels = sorted(({"name": str(x["name"])[:40], "z": float(x["z"])}
                                           for x in d.get("levels", [])), key=lambda x: x["z"])
                    elif u.path == "/api/items/merge":
                        K.merge_items(s, set(d.get("ids", [])))
                    elif u.path == "/api/items/repair":
                        ids = set(d.get("ids", []))
                        done = [K.repair_item(s, it) for it in list(s.items) if it.id in ids]
                        st.autosave()
                        return self._json({**st.summary(), "repaired": [m for m in done if m]})
                    elif u.path == "/api/export":
                        if d.get("out_dir") and os.path.abspath(d["out_dir"]) != os.path.abspath(st.export_to()):
                            s.info["export_dir"] = st.study.set_out_folder(d["out_dir"])
                        res = K.export_all(s, st.export_to())
                        st.last_export = res
                        st.export_sig = s.info["export_sig"] = K.signature(s)
                        s.info["last_export"] = {k: res[k] for k in ("ok", "files", "checks")}
                        st.autosave()
                        out = st.summary()
                        out["export"] = res
                        return self._json(out)
                    elif u.path == "/api/session/load":
                        p = d.get("path", "").strip().strip('"')
                        st.s = K.Session.load(p)
                        st.graphs = {}
                        st.out_dir = os.path.dirname(os.path.abspath(p))
                        st.recall_export()
                    else:
                        return self._json({"error": "not found"}, 404)
                    st.autosave()
                    return self._json(st.summary())
            except Exception as e:  # noqa: BLE001
                return self._json({**_say(e), "trace": traceback.format_exc()[-1500:]}, 400)
    return H


def _say(e: Exception) -> dict:
    """What the user reads when a step fails: our own messages as they are, never a bare Python one."""
    if isinstance(e, PermissionError):
        f = os.path.basename(str(e.filename or ""))
        return {"error": f"{f or 'The file'} cannot be written: it is open in another program (Word, Excel, AutoCAD) or the folder is protected. Close it and try again.",
                "error_ar": f"مش قادر أكتب {f or 'الملف'}: مفتوح في برنامج تاني (Word أو Excel أو AutoCAD) أو الفولدر محمي. اقفله وجرّب تاني."}
    if isinstance(e, FileNotFoundError) and e.filename:
        return {"error": f"The file was not found: {e.filename}", "error_ar": f"الملف مش موجود: {e.filename}"}
    if isinstance(e, (ValueError, RuntimeError)) and str(e):
        return {"error": str(e), **({"error_ar": e.ar} if hasattr(e, "ar") else {})}
    k = f"{type(e).__name__}: {e}"[:140]
    return {"error": f"This step could not be finished; nothing was changed. Save the study and send this line to support: {k}",
            "error_ar": f"الخطوة دي ما كملتش ومفيش حاجة اتغيرت. احفظ الدراسة وابعت السطر ده للدعم: {k}"}


TOOL_VERSION = ".".join(__version__.split(".")[:2])


class _Server(ThreadingHTTPServer):
    """Never share a port with another (older) running copy of the tool.

    HTTPServer sets SO_REUSEADDR, which on Windows lets a second server bind a port that is already listening;
    the browser then talks to the old copy. Ask for exclusive use instead and move on to the next port."""
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        import socket
        excl = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if excl is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, excl, 1)
        super().server_bind()


LOCK_NAME = "_server.json"


def _lock_path(workdir):
    return os.path.join(workdir, LOCK_NAME)


def _release_lock(st):
    try:
        fp = _lock_path(st.workdir)
        with open(fp, encoding="utf8") as fh:
            mine = json.load(fh).get("pid") == os.getpid()
        if mine:  # after the file is closed: Windows does not delete an open file
            os.remove(fp)
    except Exception:  # noqa: BLE001
        pass


def _running_copy(workdir):
    """URL + version of a copy that is already serving this work folder, else None."""
    from urllib.request import urlopen
    try:
        with open(_lock_path(workdir), encoding="utf8") as fh:
            info = json.load(fh)
        with urlopen(info["url"] + "api/version", timeout=1.5) as r:
            v = json.loads(r.read().decode("utf8"))
        return info["url"], v.get("version")
    except Exception:  # noqa: BLE001
        return None


def _stop_copy(url):
    from urllib.request import Request, urlopen
    try:
        urlopen(Request(url + "api/shutdown", data=b"{}", method="POST"), timeout=3).read()
        time.sleep(0.8)
    except Exception:  # noqa: BLE001
        pass


def open_window(url: str):
    """Open the app in its own window (Edge / Chrome --app on Windows), else the default browser."""
    if os.name == "nt":
        import shutil
        import subprocess

        from ..core import outside
        cands = [os.path.expandvars(p) for p in (
            r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
            r"%LocalAppData%\Google\Chrome\Application\chrome.exe")]
        cands.append(shutil.which("msedge") or "")
        for exe in cands:
            if exe and os.path.isfile(exe):
                try:
                    with outside.clean() as env:
                        subprocess.Popen([exe, f"--app={url}", "--window-size=1440,900", "--no-first-run"], close_fds=True, env=env)
                    return
                except OSError:
                    continue
    webbrowser.open(url)


def _watchdog(st, srv, grace=180.0):
    """App mode: once the window stops sending its heartbeat (closed), save and stop the server. Minimised windows
    throttle timers to about once a minute, hence the long grace time."""
    while True:
        time.sleep(5)
        if time.time() - st.last_ping > grace:
            try:
                st.autosave() if st.s else None
                st.study.autosave()
                st.flush()
            finally:
                _release_lock(st)
                srv.shutdown()
            return


def serve(port: int = 8765, workdir: str | None = None, open_browser: bool = True, drawing: str | None = None,
          block: bool = True, app_mode: bool = False, project: str | None = None):
    for f in (sys.stdout, sys.stderr):  # an Arabic folder name must not stop the start on a Windows code-page console
        if hasattr(f, "reconfigure"):
            try:
                f.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass
    workdir = os.path.abspath(workdir or os.path.join(os.path.expanduser("~"), "FG_Converter"))
    os.makedirs(workdir, exist_ok=True)
    if app_mode and not drawing and not project:
        other = _running_copy(workdir)
        if other and other[1] == TOOL_VERSION:  # already running: just show it
            print(f"Already running at {other[0]}")
            if open_browser:
                open_window(other[0])
            return None, None, other[0]
        if other:  # an older / different version: stop it so the user gets this one
            _stop_copy(other[0])
    st = State(workdir)
    st.app_mode = app_mode
    if drawing:
        st.open(drawing)
    if project:
        from ..core.model import Project
        st.study.set_project(Project.load(project), os.path.abspath(project))
    else:  # continue where the user stopped (autosave of the last session)
        try:
            from ..core.model import Project
            if os.path.isfile(st.study.autosave_path()) and app_mode:
                ap_ = st.study.autosave_path()
                try:
                    with open(ap_ + ".path", encoding="utf8") as fh:
                        last = fh.read().strip()
                except OSError:
                    last = ""
                st.study.set_project(Project.load(ap_), last if last and os.path.isfile(last) else "", True)
        except Exception:  # noqa: BLE001
            pass
    srv = None
    for p in [*range(port, port + 20), 0]:                      # 0 = any port the system has left
        try:
            srv = _Server(("127.0.0.1", p), make_handler(st))
            port = srv.server_address[1]
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit("No free port found.")
    st.server = srv
    url = f"http://127.0.0.1:{port}/"
    st.url = url
    try:
        with open(_lock_path(workdir), "w", encoding="utf8") as fh:
            json.dump({"url": url, "pid": os.getpid(), "version": TOOL_VERSION}, fh)
    except OSError:
        pass
    print(f"F&G Mapping Suite v{TOOL_VERSION} running at {url}  (Ctrl+C to stop)")
    print(f"Work folder: {st.workdir}")
    if open_browser:
        threading.Timer(0.5, lambda: (open_window if app_mode else webbrowser.open)(url)).start()
    if app_mode:
        st.last_ping = time.time() + 60  # time for the window to start
        threading.Thread(target=_watchdog, args=(st, srv), daemon=True).start()
    if not block:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, st, url
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        _release_lock(st)
    return srv, st, url


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fgsuite.web", description="F&G Mapping Suite (local web app)")
    ap.add_argument("drawing", nargs="?", help="DXF to open at start")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--workdir", default=None, help="work / output folder (default ~/FG_Converter)")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--app", action="store_true", help="desktop-app mode: own window, single instance, exits on close")
    ap.add_argument("--project", default=None, help="study (.fgs) to open")
    a = ap.parse_args(argv if argv is not None else sys.argv[1:])
    serve(a.port, a.workdir, not a.no_browser, a.drawing, app_mode=a.app, project=a.project)


if __name__ == "__main__":
    main()
