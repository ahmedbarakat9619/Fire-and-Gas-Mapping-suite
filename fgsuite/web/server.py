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
import traceback
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ..core import cad_convert as K
from .page import PAGE


class State:
    def __init__(self, workdir: str):
        self.workdir = os.path.abspath(workdir)
        os.makedirs(self.workdir, exist_ok=True)
        self.s: K.Session | None = None
        self.out_dir = ""
        self.last_export = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ views
    def item_json(self, it: K.Item) -> dict:
        d = asdict(it)
        d["fp"] = [[round(x, 3), round(y, 3)] for x, y in it.footprint()]
        return d

    def summary(self) -> dict:
        s = self.s
        if s is None:
            return {"open": False, "workdir": self.workdir, "roles_all": K.ROLES, "role_help": K.ROLE_HELP}
        return {"open": True, "workdir": self.workdir, "out_dir": self.out_dir, "name": s.name, "source": s.source,
                "info": s.info, "settings": s.settings, "roles": s.roles, "defaults": s.defaults,
                "roles_all": K.ROLES, "role_help": K.ROLE_HELP, "units_all": list(K.C.UNITS),
                "items": [self.item_json(it) for it in s.items], "leaks": [asdict(l) for l in s.leaks],
                "zones": s.zones, "last_export": self.last_export}

    def default_out(self):
        return os.path.join(self.workdir, (self.s.name if self.s else "drawing") + "_Detect3D")

    # ------------------------------------------------------------------ actions
    def open(self, path: str):
        self.s = K.open_drawing(path)
        self.out_dir = self.default_out()
        self.last_export = None
        sess = os.path.join(self.out_dir, f"{self.s.name}_session.json")
        if os.path.exists(sess):  # continue where the user stopped
            try:
                old = K.Session.load(sess)
                if os.path.abspath(old.source) == self.s.source:
                    old.info = self.s.info
                    self.s = old
            except Exception:  # noqa: BLE001
                pass

    def autosave(self):
        if self.s:
            os.makedirs(self.out_dir, exist_ok=True)
            self.s.save(os.path.join(self.out_dir, f"{self.s.name}_session.json"))


def make_handler(st: State):
    class H(BaseHTTPRequestHandler):
        server_version = "FGConverter/1.0"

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
            n = int(self.headers.get("Content-Length", "0") or 0)
            return self.rfile.read(n) if n else b""

        def _need(self):
            if st.s is None:
                raise ValueError("Open a DXF first.")
            return st.s

        # -------------------------------------------------------------- routes
        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path in ("/", "/index.html"):
                    return self._send(200, PAGE.encode("utf8"), "text/html; charset=utf-8")
                if u.path == "/favicon.ico":
                    return self._send(204, b"", "image/x-icon")
                if u.path == "/api/state":
                    return self._json(st.summary())
                if u.path == "/api/geometry":
                    return self._json(K.viewer_geometry(self._need()))
                if u.path == "/api/file":
                    p = os.path.abspath(q.get("path", [""])[0])
                    roots = [st.workdir, os.path.abspath(st.out_dir or st.workdir)]
                    if not any(p.startswith(r + os.sep) or p == r for r in roots) or not os.path.isfile(p):
                        return self._json({"error": "file not available"}, 404)
                    with open(p, "rb") as fh:
                        data = fh.read()
                    ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
                    disp = "inline" if ctype.startswith("image/") else "attachment"
                    return self._send(200, data, ctype, {"Content-Disposition": f'{disp}; filename="{os.path.basename(p)}"'})
                return self._json({"error": "not found"}, 404)
            except Exception as e:  # noqa: BLE001
                return self._json({"error": str(e), "trace": traceback.format_exc()[-1500:]}, 400)

        def do_POST(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                with st.lock:
                    if u.path == "/api/upload":
                        name = os.path.basename(q.get("name", ["drawing.dxf"])[0]) or "drawing.dxf"
                        if not name.lower().endswith(".dxf"):
                            raise ValueError("Only DXF files can be read (AutoCAD: SAVEAS -> AutoCAD 2018 DXF).")
                        up = os.path.join(st.workdir, "uploads")
                        os.makedirs(up, exist_ok=True)
                        p = os.path.join(up, name)
                        with open(p, "wb") as fh:
                            fh.write(self._body())
                        st.open(p)
                        return self._json(st.summary())
                    d = json.loads(self._body() or b"{}")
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
                        if "roles" in d:
                            s.roles.update({k: v for k, v in d["roles"].items() if v in K.ROLES})
                        if "defaults" in d:
                            s.defaults.update({k: float(v) for k, v in d["defaults"].items()})
                        if d.get("out_dir"):
                            st.out_dir = os.path.abspath(d["out_dir"])
                        if d.get("name"):
                            s.name = d["name"]
                    elif u.path == "/api/window":
                        if d.get("clear"):
                            s.settings["window"] = []
                        else:
                            K.set_window_local(s, d["x0"], d["y0"], d["x1"], d["y1"])
                    elif u.path == "/api/origin":
                        K.set_origin_local(s, float(d["x"]), float(d["y"]))
                    elif u.path == "/api/recognise":
                        res = K.recognise(s)
                        st.autosave()
                        out = st.summary()
                        out["recognition"] = res
                        return self._json(out)
                    elif u.path == "/api/items":
                        s.items = [K.Item.from_dict(x) for x in d.get("items", [])]
                    elif u.path == "/api/leaks":
                        s.leaks = [K.Leak(**{k: v for k, v in x.items() if k in K.Leak.__dataclass_fields__})
                                   for x in d.get("leaks", [])]
                    elif u.path == "/api/zones":
                        s.zones = d.get("zones", [])
                    elif u.path == "/api/export":
                        if d.get("out_dir"):
                            st.out_dir = os.path.abspath(d["out_dir"])
                        res = K.export_all(s, st.out_dir)
                        st.last_export = res
                        out = st.summary()
                        out["export"] = res
                        return self._json(out)
                    elif u.path == "/api/session/load":
                        p = d.get("path", "").strip().strip('"')
                        st.s = K.Session.load(p)
                        st.out_dir = os.path.dirname(os.path.abspath(p))
                    else:
                        return self._json({"error": "not found"}, 404)
                    st.autosave()
                    return self._json(st.summary())
            except Exception as e:  # noqa: BLE001
                return self._json({"error": str(e), "trace": traceback.format_exc()[-1500:]}, 400)
    return H


def serve(port: int = 8765, workdir: str | None = None, open_browser: bool = True, drawing: str | None = None,
          block: bool = True):
    st = State(workdir or os.path.join(os.path.expanduser("~"), "FG_Converter"))
    if drawing:
        st.open(drawing)
    srv = None
    for p in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), make_handler(st))
            port = p
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit("No free port found.")
    url = f"http://127.0.0.1:{port}/"
    print(f"F&G Mapping Suite - DXF -> Detect3D converter running at {url}  (Ctrl+C to stop)")
    print(f"Work folder: {st.workdir}")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    if not block:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, st, url
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return srv, st, url


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fgsuite.web", description="DXF -> Detect3D converter (local web tool)")
    ap.add_argument("drawing", nargs="?", help="DXF to open at start")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--workdir", default=None, help="work / output folder (default ~/FG_Converter)")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv if argv is not None else sys.argv[1:])
    serve(a.port, a.workdir, not a.no_browser, a.drawing)


if __name__ == "__main__":
    main()
