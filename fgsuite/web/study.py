"""Study API of the unified web app: the whole F&G mapping study (project, philosophy, plant, ranking, design
basis, detector layout + coverage, Detect3D hand-over / import, effectiveness, justification, report) on top of
the same core engine as the desktop UI. Mounted under /study/ by server.py.

The page holds the project as JSON and sends it back whole on every change (POST /study/project): simple, and
the page keeps its own undo history. Calculations answer with plain JSON (numbers, lists).
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import zlib
from dataclasses import asdict, replace

import numpy as np

from ..core import refdata as R
from ..core.wind import DIRS as WIND_DIRS
from ..core.isa_check import confirm_scenarios, scenario_state, scenarios_of, stamp_scenarios
from ..core.model import (Detector, Fitting, LeakSource, Obstacle, PipeRun, Project, UserDecision)
from . import native

HAZ = ("fire", "gas", "toxic")
SHAPE_F = ("x", "y", "z", "x0", "y0", "x1", "y1", "z0", "z1", "x2", "y2", "z2", "length", "width", "height", "elevation", "floor_z", "ceiling_z", "lx", "ly", "lz", "od")


def _shape_sig(o) -> int:
    """Size and place of an item in one number: enough to see that it was changed."""
    return zlib.crc32(repr([round(float(getattr(o, f)), 3) for f in SHAPE_F if hasattr(o, f)]).encode())


OVER = 1e-4                # grade A* asks for more than its target
MOST = 250                 # detectors one automatic run may add in one zone, unless the engineer gives a number


def _r(v, n=4):
    return None if v is None else round(float(v), n)


class Study:
    drawing_state = None  # the drawing tool's state, set by the server
    def __init__(self, workdir: str):
        self.workdir = workdir
        self.p = Project()
        self.path = ""
        self.dirty = False
        self.lock = threading.RLock()
        self.pending_scan = None
        self.progress = {}
        self.answers = {}         # stamps of earlier scenario answers, for undo
        self.cov_cache = {}
        self.lives = {}          # zone|hazard -> core.live.Live, what each detector sees is kept between two drags
        self.live_lock = threading.Lock()
        self._folder = None      # chosen output folder, read from the work folder on first use
        self.folders = set()     # every folder files were written to (the page may read them back)
        self.now = ""            # folder of the request being answered

    # ------------------------------------------------------------------ persistence
    def autosave_path(self):
        os.makedirs(self.workdir, exist_ok=True)
        return os.path.join(self.workdir, "_autosave.fgs")

    def autosave(self):
        try:
            self.p.save(self.autosave_path())
            with open(self.autosave_path() + ".path", "w", encoding="utf8") as fh:
                fh.write(self.path or "")
        except Exception:  # noqa: BLE001
            pass

    def set_project(self, p: Project, path: str = "", dirty=False):
        from ..core.streams import infer
        R.use_own(p.library)
        infer(p)
        self.p, self.path, self.dirty = p, path, dirty
        self.cov_cache = {}
        self.answers = {}
        self.pending_scan = None

    # ------------------------------------------------------------------ derived data
    def derived(self) -> dict:
        from ..core.design_basis import all_decisions, recommend_gas_philosophy, recommend_method, zone_basis
        from ..core.ranking import determine_phase, rank_equipment, rank_zone
        from ..core import coverage as COV
        from ..core import zone_rules as ZR
        p = self.p
        ign = p.d3d_settings.get("ignition_for_gas", True)
        ranking, basis, vert = {}, {}, {}
        for z in p.zones:
            zr = rank_zone(p, z)
            ranking[z.id] = {hz: {"grade": r.grade, "target": r.target, "min_acc": r.min_acceptable,
                                  "rank": _r(r.rank, 2), "governing": r.governing_tag, "overridden": r.overridden}
                             for hz, r in zr.items()}
            b = zone_basis(p, z)
            basis[z.id] = {"fire_rho_kw": b.fire_rho_kw, "gas_cloud_m": b.gas_cloud_m, "toxic_cloud_m": b.toxic_cloud_m,
                           "fire_range_factor": _r(b.fire_range_factor, 3), "fire_range_free": _r(b.fire_range_free, 3),
                           "gas_sources": [q[0] for q in COV.source_basis(p, z, "gas")] if z.covers("gas") else [],
                           "gas_release": z.covers("gas") and COV.release_wanted(p, z, "gas"),
                           "fire_sources": [q[0] for q in COV.source_basis(p, z, "fire")] if z.covers("fire") else [],
                           "fire_known": len(COV.release_points(p, z, "fire")) if z.covers("fire") and p.philosophy.fire_basis == "all" else 0,
                           "left": {h: [e.tag for e in COV.rated_equipment(p, z, h)[1]] for h in HAZ if z.covers(h) and zr[h].grade != "N/A"}}
            try:
                vr = ZR.fire_vertical(p, z) if z.hazards == "fire" else ZR.gas_vertical(p, z)
                vert[z.id] = {"z0": vr.z0, "z1": vr.z1, "basis": vr.basis, "why_en": vr.why_en, "why_ar": vr.why_ar, "hall": ZR.high_hall(p, z) if z.hazards == "gas" else None}
            except Exception:  # noqa: BLE001
                pass
        eq, shared = {}, {}

        def rank_row(e, z):
            return {hz: {"applicable": r.applicable, "L": _r(r.likelihood, 2), "C": _r(r.consequence, 2), "rank": _r(r.rank, 2), "grade": r.grade,
                         "trace": list(r.trace), "parts": r.parts} for hz, r in rank_equipment(e, z, ign, p).items()}
        for z in p.zones:                      # equipment of another zone that this one ranks too, with the factors of this zone
            for e in p.zone_equipment(z.id):
                if e.zone_id != z.id:
                    shared.setdefault(e.id, {})[z.id] = rank_row(e, z)
        for e in p.equipment:
            z = p.zone(e.zone_id)
            ph, why = determine_phase(e, p.info.ambient_c)
            row = {"phase": ph, "phase_why": why}
            if z:
                row["rank"] = rank_row(e, z)
            if e.id in shared:
                row["by"] = shared[e.id]
            eq[e.id] = row
        try:
            dec = [asdict(d) for d in all_decisions(p)]
        except Exception as ex:  # noqa: BLE001
            dec = [{"topic": "error", "choice": str(ex), "why_en": "", "why_ar": "", "ref": "", "zone": ""}]
        try:
            m = recommend_method(p)
            method = asdict(m)
        except Exception:  # noqa: BLE001
            method = None
        link = self.drawing_link()
        try:
            from ..core import isa_check as IC
            isa = IC.check(p, self.known_coverage())
        except Exception as ex:  # noqa: BLE001
            isa = [{"key": "error", "clause": "", "en": str(ex), "ar": str(ex), "state": "open", "note": "", "note_ar": "", "at": "", "ask": "", "ask_ar": "", "answer": ""}]
        from ..core import placement as PL
        from ..core import workflow as WF
        from ..core.integrity import stale
        place = {z.id: {hz: {"model": PL.best_model(p, z, hz), **dict(zip(("z", "why_en", "why_ar"), PL.mount_height(p, z, hz)))}
                        for hz in HAZ if z.covers(hz)} for z in p.zones}
        cov = self.known_coverage()
        return {"governs": {k: v for k, v in WF.governing(p, None).items()}, "gas_alt": {z.id: rank_zone(p, z, not ign)["gas"].grade for z in p.zones if z.covers("gas")}, "place": place, "guide": WF.guide(p, cov, link["results_stale"]), "coverage": cov, "d3d_stale": [i for i, x in enumerate(p.d3d_results) if stale(p, x)], "ranking": ranking, "basis": basis, "vertical": vert, "equipment": eq, "decisions": dec,
                "drawing": link, "method": method, "gas_rec": asdict(recommend_gas_philosophy(p)), "isa": isa, "null_issues": ZR.null_zone_issues(p), "readiness": self.readiness(ranking)}

    def readiness(self, ranking) -> list:
        from ..core.integrity import results_for
        p = self.p
        out = []
        miss = [k for k, _, _ in R.REQUIRED_INPUTS if not p.info.inputs_available.get(k)]
        out.append([not miss, f"EGPC §9.1 inputs: {len(R.REQUIRED_INPUTS) - len(miss)}/{len(R.REQUIRED_INPUTS)} available",
                    f"المدخلات EGPC §9.1: {len(R.REQUIRED_INPUTS) - len(miss)}/{len(R.REQUIRED_INPUTS)} متوفرة"])
        out.append([bool(p.zones), f"Mapping zones: {len(p.zones)}", f"مناطق الـ Mapping: {len(p.zones)}"])
        out.append([bool(p.equipment) and all(e.zone_id for e in p.equipment), f"Equipment: {len(p.equipment)} (all in a zone?)",
                    f"المعدات: {len(p.equipment)} (كلها مرتبطة بمنطقة؟)"])
        out.append([bool(p.detectors), f"Detectors: {len(p.detectors)}", f"الكواشف: {len(p.detectors)}"])
        for z in p.zones:
            for hz in HAZ:
                g = ranking.get(z.id, {}).get(hz, {}).get("grade", "N/A")
                if g == "N/A":
                    continue
                has = bool(results_for(p, z.id, hz))
                out.append([has, f"{z.name} / {hz}: grade {g} - " + ("Detect3D results imported" if has else
                                                                     "no Detect3D results yet (built-in engine only)"),
                            f"{z.name} / {hz}: الدرجة {g} - " + ("نتائج Detect3D مستوردة" if has else "لا توجد نتائج Detect3D بعد")])
        if self.drawing_link()["results_stale"]:
            out.append([False, "The 3D model changed after the Detect3D results were imported: run Detect3D again",
                        "الموديل 3D اتغير بعد استيراد نتائج Detect3D: شغّل Detect3D تاني"])
        out.append([bool(p.info.prepared_by), "Prepared by", "اسم المُعد"])
        return out

    def own_default(self, new: dict | None = None) -> dict:
        """The flame detector this engineer starts every new study with; kept in the work folder. ``new`` = {} forgets it."""
        f = os.path.join(self.workdir, "_flame_detector.json")
        if new is not None:
            if new:
                with open(f, "w", encoding="utf-8") as fh:
                    json.dump(new, fh, ensure_ascii=False)
            elif os.path.exists(f):
                os.remove(f)
            return new
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
            return d if isinstance(d, dict) and isinstance(d.get("name"), str) else {}
        except (OSError, ValueError):
            return {}

    def with_default(self, p: Project) -> Project:
        """A new study: the flame detector of the engineer, with its data when it is an entry of their own."""
        d = self.own_default()
        if d.get("name"):
            own = d.get("own")
            if isinstance(own, dict):
                p.library = {**p.library, "detectors": [x for x in p.library.get("detectors", []) if x.get("name") != d["name"]] + [own]}
            R.use_own(p.library)
            if d["name"] in R.FLAME_DETECTOR_LIBRARY:
                p.philosophy.flame_model = d["name"]
        return p

    def refs(self) -> dict:
        from ..core import applications as APP
        from ..core import fluids as FL
        fl = {n: FL.get(self.p, n) for n in FL.names(self.p)}
        return {"applications": APP.catalogue(), "references": R.REFERENCES,
                "fluid_data": {n: {"mw": f.mw, "lel": f.lel_pct, "idlh": f.idlh_ppm, "toxic": f.toxic, "ir": f.ir_detectable, "note": f.note,
                                   "buoyancy": f.buoyancy, "rd": _r(f.rel_density, 2), "fp": FL.FP_NBP.get(n, (None, None))[0],
                                   "nbp": FL.FP_NBP.get(n, (None, None))[1]} for n, f in fl.items() if f},
                "toxic_gases": R.TOXIC_GASES, "eq_freq": R.EQUIPMENT_BASE_FREQUENCY, "occ_adj": {k: v[0] for k, v in R.OCCUPANCY.items()},
                "ign_adj": {k: v[0] for k, v in R.IGNITION.items()}, "cong_adj": {k: v[0] for k, v in R.CONGESTION.items()},
                "phase_c": R.PHASE_CONSEQUENCE, "grades": {"fire": R.FIRE_GRADES, "gas": R.FLAM_GRADES, "toxic": R.TOXIC_GRADES},
                "equipment_types": list(R.EQUIPMENT_AR.keys()), "equipment_ar": R.EQUIPMENT_AR, "eq_like": R.EQUIPMENT_LIKE,
                "occupancy": list(R.OCCUPANCY_AR.keys()), "occupancy_ar": R.OCCUPANCY_AR,
                "ignition": list(R.IGNITION_AR.keys()), "ignition_ar": R.IGNITION_AR,
                "congestion": list(R.CONGESTION_AR.keys()), "congestion_ar": R.CONGESTION_AR,
                "phase_ar": R.PHASE_AR, "grade_ar": R.GRADE_AR,
                "flame_lib": R.FLAME_DETECTOR_LIBRARY, "default_flame": R.DEFAULT_FLAME, "user_flame": self.own_default().get("name", ""), "gas_lib": R.GAS_DETECTOR_LIBRARY,
                "det_kinds": R.DETECTOR_KINDS, "det_kinds_ar": R.DETECTOR_KIND_AR,
                "required_inputs": R.REQUIRED_INPUTS, "wind_dirs": list(WIND_DIRS), "fluids": FL.names(self.p),
                "escape": {k: v[1] for k, v in R.ESCAPE.items()}, "escape_ar": R.ESCAPE_AR, "min_setpoint": R.MIN_SETPOINT_BY_GAS, "egpc": R.EGPC, "isa": R.ISA,
                "native_dialogs": native.available(), "folder_dialog": native.has_folders()}

    def state(self, with_refs=False) -> dict:
        out = {"project": self.p.to_dict(), "path": self.path, "dirty": self.dirty, "derived": self.derived(),
               "workdir": self.workdir}
        if with_refs:
            out["refs"] = self.refs()
        return out

    # ------------------------------------------------------------------ coverage of every zone (dashboard, checks)
    def _cov_sig(self) -> str:
        from ..core.coverage import signature
        return signature(self.p)

    def known_coverage(self) -> dict | None:
        """Coverage of all graded zone hazards when it was calculated for exactly this model."""
        c = self.cov_cache.get("all")
        return c[1] if c and c[0] == self._cov_sig() else None

    def coverage_all(self) -> dict:
        from ..core import placement as PL
        from ..core import wind as WD
        from ..core.coverage import KINDS_FOR, TooBig, achieved, beam_blocked, result, zone_detectors_for
        from ..core.occlusion import project_solids
        from ..core.ranking import rank_zone
        from ..core.report import verdict
        have = self.known_coverage()
        if have is not None:
            return have
        p, out, sig = self.p, {}, self._cov_sig()
        need, solids = 2 if p.philosophy.two_oo_n() else 1, project_solids(p)
        for z in p.zones:
            for hz, r in rank_zone(p, z).items():
                if r.grade == "N/A":
                    continue
                n = len(zone_detectors_for(p, z, hz))
                row = {"zone": z.id, "hazard": hz, "grade": r.grade, "target": r.target, "strict": r.strict, "min_acc": r.min_acceptable, "n": n,
                       "own": sum(1 for q in p.detectors if q.zone_id == z.id and q.kind in KINDS_FOR[hz]),
                       "achieved": None, "cov1": None, "cov2": None, "verdict": "-", "gap": None}
                try:
                    cr = result(p, z, hz, sig) if n else None
                except TooBig as e:
                    row.update(error=str(e), verdict="FAIL")
                    cr = None
                if cr is not None:
                    row["blocked"] = [q.tag for q in zone_detectors_for(p, z, hz) if q.kind == "opgd" and beam_blocked(q, solids)]
                    if cr.n_points:
                        v = achieved(p, cr)
                        row.update(achieved=_r(v), cov1=_r(cr.cov_1oon), cov2=_r(cr.cov_2oon), verdict=verdict(v, r.target, r.min_acceptable, r.strict),
                                   gap=PL.gap(cr, need), whole=_r(cr.whole_box(need)) if z.graded_mode != "zone" and p.zone_equipment(z.id) else None)
                    if cr.n_points and v >= r.target - 1e-9:       # the average is there: does it hide a group of sources?
                        row["low_parts"] = [q["names"] for q in WD.sub_zones(p, z, hz, cr) if q["achieved"] < r.target - 1e-9]
                out[f"{z.id}|{hz}"] = row
        self.cov_cache["all"] = (sig, out)
        return out

    def auto_layout(self, d: dict) -> dict:
        """Detectors for every graded zone hazard that has not reached its target yet, or has a sub-zone that has not: technology and height from the fluid,
        voting and target from the philosophy, unless ``d`` says otherwise.

        ``only``: list of "zone|hazard". ``types``: gas detectors to use, "point" | "beam" | "both" | "compare" (all three are laid
        out and shown side by side). ``fresh``: the detectors placed before go first, except existing and locked ones. ``model``,
        ``height``, ``target``, ``k``, ``n`` (most new detectors), ``exact`` (use n of them for the best coverage), ``price`` (of an
        open path pair in point detectors), ``leaks`` (every confirmed leak source seen), ``quality`` fast | normal | best."""
        import copy

        from ..core.optimizer import improve_existing, optimise
        from ..core.placement import KIND
        p, rows, new, changes, gone = self.p, [], [], {}, []
        cov = self.coverage_all()
        need = int(d["k"]) if d.get("k") else 2 if p.philosophy.two_oo_n() else 1
        fresh, goal = bool(d.get("fresh")), float(d["target"]) if d.get("target") else None
        from ..core.workflow import governing
        gov, todo = governing(p, None), []
        for k, r in cov.items():
            g = gov.get(k)
            if r["strict"]:
                r = {**r, "target": r["target"] + OVER}
            if g and g["source"] != "Detect3D":
                g = None
            if d.get("only") and k not in d["only"]:
                continue
            if goal:
                r = {**r, "target": goal, "min_acc": min(r["min_acc"], goal)}
            if g and g["verdict"] == "FAIL" and r["achieved"] is not None and not goal:      # Detect3D sees less than the suite: aim higher by that difference
                t = round(min(max(r["target"], r["achieved"] + r["target"] - g["achieved"]), .98 if r["achieved"] < .97 else 1.0), 3)      # above that the last points have to come from somewhere too
                todo.append({**r, "target": t, "min_acc": t})
            elif fresh or goal or d.get("exact") or r["verdict"] != "PASS" or r.get("low_parts"):
                todo.append(r)
        w = copy.deepcopy(p)  # the proposal grows here: what is placed for one zone counts in the next one
        if fresh:
            fam = {"fire": ("flame",), "gas": ("point_gas", "opgd"), "toxic": ("toxic",)}
            for r in todo:
                gone += [x.id for x in w.detectors if x.zone_id == r["zone"] and x.kind in fam[r["hazard"]] and not x.existing and not x.locked]
            w.detectors = [x for x in w.detectors if x.id not in set(gone)]
        old_first = p.info.phase == "existing" and d.get("existing_first", True) and not d.get("exact")
        types = d.get("types") or ("both" if d.get("beams", True) else "point")
        quality = d.get("quality") or "normal"
        for n, r in enumerate(todo):
            self.progress["auto_layout"] = int(100 * n / max(len(todo), 1))
            z, hz = w.zone(r["zone"]), r["hazard"]
            before, ch = None, []
            if old_first:  # EGPC 7.2: turn, then move within the cable slack, then add
                ch, before, _after = improve_existing(w, z, hz, r["target"], need, float(d.get("slack", 3.0)))
                for c in ch:
                    q = next(x for x in w.detectors if x.id == c["id"])
                    if q.locked:
                        continue
                    for k, v in c["new"].items():
                        setattr(q, k, v)
                    first = changes.get(c["id"])
                    changes[c["id"]] = {**c, "old": first["old"], "what": "move" if "move" in (c["what"], first["what"]) else "aim"} if first else c
            model = d.get("model") or ""
            lib = R.FLAME_DETECTOR_LIBRARY.get(model) or R.GAS_DETECTOR_LIBRARY.get(model) or {}
            if model and (hz == "fire") != (model in R.FLAME_DETECTOR_LIBRARY) or lib.get("kind") not in (None, KIND[hz], "flame"):
                model = ""
            tmpl = self._template(z, hz, model, d.get("height"))
            pitch = float(d.get("spacing") or self._spacing(z, hz))
            tries = [types] if hz == "gas" and types != "compare" else ["point", "beam", "both"] if hz == "gas" else ["point"]
            alts = []
            for ty in tries:
                got, hist = optimise(w, z, hz, tmpl, r["target"], need, int(d.get("n") or MOST), pitch, beams={"point": False, "beam": "only", "both": True}[ty],
                                     quality=quality, leaks=bool(d.get("leaks")), price=float(d["price"]) if d.get("price") else None, exact=bool(d.get("exact")),
                                     levels=False if d.get("height") and hz == "fire" else "mast" if d.get("masts") else True)
                nb = sum(x.kind == "opgd" for x in got)
                from ..core.optimizer import beam_cost
                pr = float(d["price"]) if d.get("price") else beam_cost(w, z, tmpl.z)
                alts.append({"type": ty, "points": len(got) - nb, "beams": nb, "cost": _r(len(got) - nb + nb * pr, 1), "after": _r(hist[-1][1]) if hist else None,
                             "got": got, "hist": hist})
            if hz == "fire" and not model and not d.get("exact") and not d.get("n") and alts[0]["after"] is not None and alts[0]["after"] < r["target"] - 1e-6:
                # out of reach at the sensitivity of the study: the next higher settings of the same detector, shown beside it
                me = R.FLAME_DETECTOR_LIBRARY.get(tmpl.model) or {}
                fam = sorted((q["range_m"], k) for k, q in R.FLAME_DETECTOR_LIBRARY.items() if me.get("family") and q.get("family") == me["family"] and q["range_m"] > me["range_m"])
                for _range, k in fam:
                    got, hist = optimise(w, z, hz, self._template(z, hz, k, d.get("height")), r["target"], need, MOST, pitch, quality=quality, leaks=bool(d.get("leaks")),
                                         levels=False if d.get("height") else "mast" if d.get("masts") else True)
                    alts[0]["type"] = tmpl.model
                    alts.append({"type": k, "points": len(got), "beams": 0, "cost": len(got), "after": _r(hist[-1][1]) if hist else None, "got": got, "hist": hist})
                    if hist and hist[-1][1] >= r["target"] - 1e-6:
                        break
            ok = [a for a in alts if a["after"] is not None and a["after"] >= r["target"] - 1e-6]
            best = min(ok, key=lambda a: a["cost"]) if ok else max(alts, key=lambda a: a["after"] or 0)
            got, hist = best["got"], best["hist"]
            w.detectors += got
            new += got
            start = hist[0][1] if hist else None
            cap, after = int(d.get("n") or MOST), hist[-1][1] if hist else None
            stop = "" if d.get("exact") or after is None or after >= r["target"] - 1e-6 else "cap" if len(got) >= cap else "none"
            more = 0
            if stop == "cap" and len(hist) > 3:           # at the rate of the last ones, at least so many more
                k = max(len(hist) // 3, 1)
                more = int((r["target"] - after) / max((hist[-1][1] - hist[-1 - k][1]) / (hist[-1][0] - hist[-1 - k][0] or 1), 1e-4)) + 1
            rows.append({"stop": stop, "masts": bool(d.get("masts")), "more": min(more, 999), "bands": self._open_bands(w, z, hz, need) if stop else [],
                         **(self._levels_note(w, z, need, got, tmpl.z, r["target"]) if hz == "fire" and got else {}),
                         "zone": z.id, "hazard": hz, "added": len(got), "changed": len(ch), "before": _r(before if ch else start) if not fresh else r["achieved"], "start": _r(start),
                         "after": _r(hist[-1][1]) if hist else None, "target": r["target"], "min_acc": r["min_acc"],
                         "history": [[k, _r(c)] for k, c in hist], "ids": [x.id for x in got], "type": best["type"],
                         "alts": [{**{k: v for k, v in a.items() if k not in ("got", "hist")}, "new": [asdict(x) for x in a["got"]],
                                   "history": [[k, _r(c)] for k, c in a["hist"]]} for a in alts] if len(alts) > 1 else [],
                         "one": self._alarm_only_count(w, z, hz, r["target"], got) if need == 2 and len(got) >= (5 if hz == "gas" else 8) and not d.get("exact") else None})
        self.progress["auto_layout"] = 100
        idle = self._idle_existing(w) if any(x.existing for x in w.detectors) else []
        return {"idle": idle, "new": [asdict(x) for x in new], "changes": list(changes.values()), "rows": rows, "removed": gone}

    def _levels_note(self, w, z, need, got, mount, target) -> dict:
        """What the engineer has to know about flame detectors in a tall zone: "high" = [tag, height, what carries it (or "")] of those far
        above the usual height, "ground" = share seen of the first metres when that is less than the target."""
        import numpy as np

        from ..core.coverage import build_grid, detector_mask, zone_detectors_for
        from ..core.occlusion import project_solids
        from ..core.optimizer import GROUND_M, carrier, ground_cover
        out = {"high": [[x.tag, _r(x.z, 1), carrier(w, z, x)] for x in got if x.z > mount + 3], "ground": None}
        if z.ceiling_z - z.floor_z > 3 * GROUND_M:
            g = build_grid(w, z, None, hazard="fire")
            pts, solids = g.pts[g.graded], project_solids(w)
            if len(pts):
                v = ground_cover(np.sum([detector_mask(w, z, x, "fire", pts, solids) for x in zone_detectors_for(w, z, "fire")], axis=0, dtype=int), pts, z, need)
                out["ground"] = _r(v) if v < target - .005 else None
        return out

    def _open_bands(self, w, z, hz, k) -> list:
        """[[from, to, share seen]] of the heights of a zone where less than half of the volume is seen, in metres."""
        import numpy as np

        from ..core.coverage import build_grid, detector_mask, zone_detectors_for
        from ..core.occlusion import project_solids
        g = build_grid(w, z, None, hazard=hz)
        pts, solids = g.pts[g.graded], project_solids(w)
        if not len(pts):
            return []
        cn = np.zeros(len(pts), int)
        for x in zone_detectors_for(w, z, hz):
            cn += detector_mask(w, z, x, hz, pts, solids)
        out, step = [], max(1.0, round((z.ceiling_z - z.floor_z) / 8, 1))
        for i in range(8):
            a, b = z.floor_z + i * step, z.floor_z + (i + 1) * step
            q = (pts[:, 2] >= a) & (pts[:, 2] < b)
            v = float((cn[q] >= k).mean()) if q.any() else 1.0
            if v < .5:
                if out and abs(out[-1][1] - a) < 1e-6:
                    out[-1] = [out[-1][0], _r(min(b, z.ceiling_z), 1), _r(min(out[-1][2], v))]
                else:
                    out.append([_r(a, 1), _r(min(b, z.ceiling_z), 1), _r(v)])
        return out

    def _idle_existing(self, w) -> list:
        """Tags of existing detectors that see (almost) nothing of any graded volume."""
        from ..core.coverage import build_grid, detector_mask
        from ..core.occlusion import project_solids
        from ..core.ranking import rank_zone
        fam, solids, best = {"fire": ("flame",), "gas": ("point_gas", "opgd"), "toxic": ("toxic",)}, project_solids(w), {}
        for z in w.zones:
            for hz, r in rank_zone(w, z).items():
                mine = [x for x in w.detectors if x.existing and x.kind in fam[hz]] if r.grade != "N/A" else []
                if mine:
                    g = build_grid(w, z, None, hazard=hz)
                    pts = g.pts[g.graded]
                    for x in mine if len(pts) else ():
                        best[x.tag] = max(best.get(x.tag, 0.0), float(detector_mask(w, z, x, hz, pts, solids).mean()))
        return sorted(t for t, v in best.items() if v < .01)

    def _alarm_only_count(self, w, z, hz, target, got):
        """How many new detectors the same target takes when one detector is enough (1ooN, alarm): shown next to a big 2ooN count."""
        from ..core.optimizer import optimise
        ids = {x.id for x in got}
        keep, w.detectors = w.detectors, [x for x in w.detectors if x.id not in ids]
        try:
            q, _h = optimise(w, z, hz, self._template(z, hz), target, 1, len(got), self._spacing(z, hz), beams="only" if all(x.kind == "opgd" for x in got) else any(x.kind == "opgd" for x in got),
                             quality="fast")
        finally:
            w.detectors = keep
        return len(q)

    def _spacing(self, z, hz) -> float:
        from ..core.design_basis import zone_basis
        b, span, thin = zone_basis(self.p, z), max(z.x1 - z.x0, z.y1 - z.y0), min(z.x1 - z.x0, z.y1 - z.y0)
        if hz == "fire":
            return round(min(max(2.0, span / 8), 6.0), 1)
        return round(max(min(max(1.0, (b.toxic_cloud_m if hz == "toxic" else b.gas_cloud_m) * .5, span / 40), 6.0, thin / 3), .5), 1)

    def _template(self, z, hz, model="", height=None) -> Detector:
        from ..core import placement as PL
        kind = PL.KIND[hz]
        if (R.GAS_DETECTOR_LIBRARY.get(model) or {}).get("kind") == "opgd":
            model = ""  # the single positions are point detectors; beams are added next to them when allowed
        t = Detector(kind=kind, model=model or PL.best_model(self.p, z, hz), zone_id=z.id,
                     z=float(height) if height not in (None, "") else PL.mount_height(self.p, z, hz)[0])
        lib = R.FLAME_DETECTOR_LIBRARY.get(t.model)
        if lib:
            t.range_m, t.hfov, t.vfov, t.edge_factor = lib["range_m"], lib["hfov"], lib["vfov"], lib["edge_factor"]
        return t

    # ------------------------------------------------------------------ coverage / optimiser
    def coverage(self, zid, hz, level=None, detectors=None, nulls=None) -> dict:
        """Coverage of one zone hazard. ``detectors`` / ``nulls``: the lists of the page while something is being dragged."""
        from types import SimpleNamespace

        from ..core import placement as PL
        from ..core.live import Live
        from ..core.ranking import rank_zone
        from ..core.report import verdict
        p = self.p
        z = p.zone(zid)
        if z is None:
            raise ValueError("Choose a zone first.")
        t = time.time()
        with self.live_lock:
            key = f"{zid}|{hz}"
            lv = self.lives.pop(key, None) or Live()
            self.lives[key] = lv                       # the last used one stays longest
            while len(self.lives) > 6:
                self.lives.pop(next(iter(self.lives)))
            q = lv.run(p, zid, hz, detectors, nulls, level)
        g = q["grid"]
        nz, ny, nx = g.shape
        r = rank_zone(p, z)[hz]
        val, n = q["achieved"], q["n"]
        vd = verdict(val, r.target, r.min_acceptable, r.strict) if val is not None else "-"
        c1, c2 = q["cov1"], q["cov2"]
        gp = PL.gap(SimpleNamespace(grid=SimpleNamespace(graded=q["graded"], pts=g.pts), counts=q["counts"]), q["k"]) if n else None
        from ..core import wind as WD
        wind = WD.coverage(p, z, hz, q["votes"]) if hz != "fire" else None
        parts = WD.sub_zones(p, z, hz, SimpleNamespace(grid=SimpleNamespace(graded=q["graded"], pts=g.pts), counts=q["counts"]))
        why = WD.factors(p, z, hz) if detectors is None and nulls is None else None      # while something is dragged the page keeps the last list
        return {"wind": wind, "parts": parts, "why": why, "zone": zid, "hazard": hz, "xs": [_r(v, 3) for v in g.xs], "ys": [_r(v, 3) for v in g.ys],
                "zs": [_r(v, 3) for v in g.zs], "nx": nx, "ny": ny, "cells": q["cells"], "level": level,
                "cov_1oon": _r(c1), "cov_2oon": _r(c2), "f0": _r(1 - c1 if n else 0), "achieved": _r(val),
                "verdict": vd, "n_points": n, "excluded": _r(1 - n / max(q["all"], 1)), "per_detector": {k: _r(v) for k, v in q["per"].items()},
                "loss": {k: _r(v) for k, v in q["loss"].items()}, "gap": gp,
                "grade": r.grade, "target": r.target, "min_acc": r.min_acceptable, "ms": int((time.time() - t) * 1000),
                "voting": p.philosophy.target_voting()}

    def optimise(self, d) -> dict:
        from ..core.optimizer import optimise
        p = self.p
        z = p.zone(d["zone"])
        hz = d["hazard"]
        tmpl = self._template(z, hz, d.get("model") or "", d.get("height"))
        key = "optimise"
        self.progress[key] = 0

        def prog(v):
            self.progress[key] = v
        from ..core.ranking import rank_zone
        goal, rk = float(d.get("target", 0.9)), rank_zone(p, z)[hz]
        if rk.strict and abs(goal - rk.target) < OVER:
            goal = rk.target + OVER
        new, hist = optimise(p, z, hz, tmpl, goal, int(d.get("k", 2)), int(d.get("n", 10)),
                             float(d.get("spacing") or self._spacing(z, hz)), progress=prog, beams=d.get("beams") or False)
        self.progress[key] = 100
        return {"new": [asdict(x) for x in new], "history": [[n, _r(c)] for n, c in hist]}

    # ------------------------------------------------------------------ drawing -> study
    def from_drawing(self, sess, opts: dict) -> dict:
        """Copy the traced 3D model into the study: pipe runs (one per straight leg), valves (fittings), surfaces /
        vessels / spheres (obstacles, bounding boxes), the equipment among them (with its type, tag and fluid, ready for
        the ranking), leak sources (the suggested ones wait for a yes in the study too). Items that came from the drawing
        before are replaced (source = 'drawing') but keep their id and what the engineer set in the study.
        opts["auto"]: only what changed in the drawing since the last copy is written, and what the engineer
        deleted in the study stays deleted."""
        from ..core import cad_convert as K
        from ..core import streams as ST
        from ..core.workflow import READ_WITH
        if sess is None:
            raise ValueError("Open a drawing in the Drawing workspace first.")
        p = self.p
        K.resolve_relations(sess)
        tag = "drawing"
        last = (p.d3d_settings.get("drawing") or {}).get("last") or {}  # values written by the previous copy
        now, auto = {}, bool(opts.get("auto"))
        keep_mine, edited = auto or not opts.get("force"), []     # sizes the engineer changed in the study stay, unless the drawing's are asked for
        hard = () if keep_mine else ("x0", "y0", "x1", "y1", "x", "y", "z", "length", "width", "elevation", "height", "z0", "z1", "floor_z", "ceiling_z")
        old = {"run": {r.name: r for r in p.pipe_runs if r.source == tag},
               "fit": {f.name: f for f in p.fittings if f.name.startswith("[drw] ")},
               "obs": {}, "leak": {l.tag: l for l in p.leak_sources if l.description.startswith("[drawing]")}}
        for o in p.obstacles:
            if o.name.startswith("[drw] "):
                old["obs"].setdefault(o.name, []).append(o)

        def keep(kind, new, key, stream=""):
            """Same identity as before; None when the engineer deleted it in the study."""
            now.setdefault(kind, []).append(key)
            before = None
            if kind != "leak":
                seen_now, sigs = _shape_sig(new), now.setdefault("shapes", {}).setdefault(kind, {}).setdefault(key, [])
                before = ((last.get("shapes", {}).get(kind) or {}).get(key) or [])[len(sigs):len(sigs) + 1]
                before = before[0] if before else None
                sigs.append(seen_now)
            if hasattr(new, "stream"):
                new.stream = now.setdefault("streams", {})[f"{kind}|{key}"] = stream
            was = old[kind].get(key)
            if isinstance(was, list):
                was = was.pop(0) if was else None
            elif was is not None:
                old[kind].pop(key)
            if was is None:
                return None if auto and last.get(kind, []).count(key) >= now[kind].count(key) else new
            new.id = was.id
            if hasattr(new, "include"):
                new.include = was.include
            if hasattr(new, "stream") and not was.stream.startswith("auto:") and last.get("streams", {}).get(f"{kind}|{key}", "") == stream:
                new.stream = was.stream           # chosen in the study; the drawing says nothing new
            if before is not None and before == seen_now and _shape_sig(was) != before:
                edited.append(key)
                if keep_mine:                     # moved or resized in the study, and the drawing did not change it since
                    for f in (*SHAPE_F, "nps"):
                        if hasattr(was, f):
                            setattr(new, f, getattr(was, f))
            return new
        p.pipe_runs = [r for r in p.pipe_runs if r.source != tag]
        p.fittings = [f for f in p.fittings if not f.name.startswith("[drw] ")]
        p.obstacles = [o for o in p.obstacles if not o.name.startswith("[drw] ")]
        if opts.get("leaks", True):
            p.leak_sources = [l for l in p.leak_sources if not l.description.startswith("[drawing]")]
        n = {"runs": 0, "fittings": 0, "obstacles": 0, "leaks": 0}
        by, kids = K._family(sess)
        for it in sess.items:
            if not it.include or it.candidate or it.kind in K.REF_KINDS:
                continue
            seen = not K.AS.blocks(it, None, sess.options())      # open items never become pipes / fittings of the study
            if (it.kind == "run" and it.cls == "pipe" or it.kind == "pipe") and not seen:
                P = (it.run_path() if it.kind == "run" else [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)])
                for k, (a, b) in enumerate(zip(P[:-1], P[1:])):
                    if math.dist(a, b) < 1e-3:
                        continue
                    new = PipeRun(name=f"{it.name}-{k + 1}", x1=_r(a[0]), y1=_r(a[1]), z1=_r(a[2]), x2=_r(b[0]),
                                  y2=_r(b[1]), z2=_r(b[2]), od=it.od, nps=it.nps, source=tag)
                    if keep("run", new, new.name, it.stream):
                        p.pipe_runs.append(new)
                        n["runs"] += 1
            elif it.kind == "valve" and not seen:
                new = Fitting(name="[drw] " + it.name, kind="valve", x=it.x, y=it.y, z=it.z, lx=it.lx, ly=it.ly, lz=it.lz)
                if keep("fit", new, new.name, it.stream):
                    p.fittings.append(new)
                    n["fittings"] += 1
            elif it.kind == "asset" and (kind := _fitting_kind(it.asset)):
                for o in obstacles_of(it, by, kids, sess.options()):
                    new = Fitting(name=o.name, kind=kind, x=_r(o.x + o.length / 2), y=_r(o.y + o.width / 2), z=_r((o.z0 + o.z1) / 2), lx=o.length, ly=o.width,
                                  lz=_r(o.z1 - o.z0), shape=o.shape, rings=o.rings, blocks=o.blocks, asset=o.asset)
                    if keep("fit", new, new.name, it.stream):
                        p.fittings.append(new)
                        n["fittings"] += 1
            else:
                new = [o for o in obstacles_of(it, by, kids, sess.options()) if keep("obs", o, o.name)]
                p.obstacles += new
                n["obstacles"] += len(new)
        if opts.get("leaks", True):
            for lk in sess.leaks:
                if K.leak_state(lk) == "rejected":
                    continue
                zid = ""
                for z in p.zones:
                    if z.x0 <= lk.x <= z.x1 and z.y0 <= lk.y <= z.y1:
                        zid = z.id
                        break
                kind = {"fitting": "flange", "user": "other"}.get(lk.kind, lk.kind if lk.kind in
                                                                 K.AS.LEAK_KINDS else "other")
                was = old["leak"].get(lk.tag)
                new = LeakSource(tag=lk.tag)
                if not keep("leak", new, lk.tag):
                    continue
                if was is not None:
                    new = was
                vals = {"kind": kind, "description": "[drawing] " + (lk.note or ""), "x": lk.x, "y": lk.y, "z": lk.z,
                        "zone_id": zid, "parent": by[lk.parent].name if lk.parent in by else "", "cone": dict(lk.cone), "confirmed": lk.confirmed}
                if lk.fluid:
                    vals["fluid"] = lk.fluid
                self._write(new, vals, last.get("leak_vals", {}).get(lk.tag) if was is not None else None, hard, edited, lk.tag)
                now.setdefault("leak_vals", {})[lk.tag] = vals
                p.leak_sources.append(new)
                n["leaks"] += 1
        n["zones"] = self._zones_from_drawing(sess, last.get("zone_vals", {}), now.setdefault("zone_vals", {}), auto, hard, edited)
        n["equipment"], n["ask"], n["left"] = self._equipment_from_drawing(sess, last, now, auto, hard, edited)
        n["edited"] = sorted(set(edited))
        n["doubt"] = now.pop("doubt")
        eq0 = len(p.equipment)
        ST.update(p)
        n["piping"] = len(p.equipment) - eq0
        n["loose"] = [len(q) for q in ST.loose(p)]
        if sess.settings:
            p.cad = {**dict(sess.settings), "linked": True}
            p.info.inputs_available.setdefault("plot", True)      # the drawing itself: the engineer can untick it
        if not auto or not last.get("eq_vals"):            # everything was read now; an automatic copy leaves older items as they were read
            p.d3d_settings["read_with"] = READ_WITH
        p.d3d_settings["drawing"] = {"source": sess.source, "sig": K.signature(sess), "wait": _waiting(sess), "last": now}
        self.dirty = True
        return n

    def _process(self):
        """The process data of the main fluid of the study, for what comes from the drawing."""
        from ..core import cad_study as CS
        from ..core import streams as ST
        s = ST.main(self.p)
        if s is None or not s.fluid:
            return CS.ProcessData(fluid="", pressure=0.0)
        return CS.ProcessData(fluid=s.fluid, pressure=s.pressure_psig, pressure_unit="psig", temp_c=s.temp_c, h2s_ppm=s.h2s_ppm, tox_gas=s.tox_gas)

    def _equipment_from_drawing(self, sess, last, now, auto, hard=(), edited=None) -> tuple:
        """Every vessel, tank, pump ... of the drawing is an equipment item of the study (id "drw-" + its id there): created once,
        then only what changes in the drawing is written. Returns (how many, how many of them have no known type)."""
        from ..core import cad_convert as K
        from ..core import cad_study as CS
        from ..core import fluids as F
        from ..core import streams as ST
        p, was_all = self.p, last.get("eq_vals", {})
        vals_all = now.setdefault("eq_vals", {})
        items = [i for i in sess.items if i.include and not i.candidate and i.kind not in K.REF_KINDS]
        try:
            texts = K.local_texts(sess, 10 ** 9)
        except (OSError, ValueError, KeyError):
            texts = []
        s0, proc = ST.main(p), self._process()
        n, ask, fresh = 0, 0, []
        drawn, left = CS.drawn_equipment(items, sess.roles, texts, [r for r in p.pipe_runs if r.include], proc)
        for e, it, v in drawn:
            fluid, words = v.fluid, v.said
            eid, box = "drw-" + it.id, (e.x, e.y, e.x + e.length, e.y + e.width)
            o = next((q for q in p.equipment if q.id == eid), None)
            was = was_all.get(it.id) if o is not None else None
            if o is None and auto and it.id in was_all:
                vals_all[it.id] = was_all[it.id]        # deleted in the study
                continue
            vals = {k: getattr(e, k) for k in ("tag", "eq_type", "x", "y", "length", "width", "elevation", "height")}
            other = ""
            if it.stream and any(q.id == it.stream for q in p.streams[1:]):
                other = it.stream
            vals["stream"] = other
            if o is None:                               # the engineer already typed it by hand: the same item from now on
                o = next((q for q in p.equipment if not q.id.startswith("drw-") and q.notes != ST.PIPING and "piping footprint" not in q.notes
                          and _overlap(box, (q.x, q.y, q.x + q.length, q.y + q.width)) > .5), None)
                if o is not None:
                    o.id, was = eid, vals
            if o is None:
                o = e
                o.id = eid
                if any(q.tag == o.tag for q in p.equipment):
                    vals["tag"] = o.tag = f"{o.tag}-{it.id}"
                src = ST.get(p, other)
                if not other and fluid and s0 is not None and s0.fluid and fluid != s0.fluid and F.get(p, fluid):
                    o.fluid, (o.flash_point_c, o.nbp_c) = fluid, F.FP_NBP.get(fluid, (None, None))
                    o.notes += f"; service '{fluid}' read from the text '{words}'"
                    ST.follow(o, s0)
                else:
                    zero = o.pressure_psig == 0 and "atmospheric" in o.notes
                    if src is not None:
                        for f in ST.FIELDS:
                            setattr(o, f, getattr(src, f))
                    if zero:
                        o.pressure_psig = 0.0
                    ST.follow(o, src, other)
                    if zero and "pressure_psig" not in o.own:
                        o.own.append("pressure_psig")
                p.equipment.append(o)
                fresh.append(o)
            else:
                self._write(o, vals, was, hard, edited, o.tag)
                if was is not None and was.get("eq_type") != vals["eq_type"] or it.eq_type:
                    o.notes = CS.type_known(o.notes)
            vals_all[it.id] = vals
            n += 1
            ask += CS.TYPE_ASK in o.notes
        ST.split(p, fresh)
        # pressure (barg) and temperature typed on the item in the drawing: its own ones, not those of its stream
        by, pt, was_pt = {q.id: q for q in p.equipment}, now.setdefault("eq_pt", {}), last.get("eq_pt", {})
        for _e, it, _v in drawn:
            o, mine, was = by.get("drw-" + it.id), [it.press, it.temp], was_pt.get(it.id, [None, None])
            if o is None:
                continue
            for f, v, w in (("pressure_psig", None if it.press is None else round(it.press * 14.5038, 2), was[0]), ("temp_c", it.temp, was[1])):
                if mine[f == "temp_c"] == w:
                    continue
                src = ST.get(p, o.stream)
                o.own = [k for k in o.own if k != f]
                if v is not None:
                    setattr(o, f, v)
                    if src is None or getattr(src, f) != v:
                        o.own.append(f)
                elif src is not None:
                    setattr(o, f, getattr(src, f))
            if mine != [None, None]:
                pt[it.id] = mine
        ids = {"drw-" + k for k in vals_all}
        here = {i.id for i in items}                    # one that was put back by the engineer stays as long as it is drawn
        p.equipment = [q for q in p.equipment if not q.id.startswith("drw-") or q.id in ids or q.id[4:] in here and q.id[4:] in {x["item"] for x in left}]
        p.d3d_settings["eq_left"] = left = CS.not_there(left, p.equipment)
        now["left"] = [q["item"] for q in left]
        # what the recognition was not sure of asks in the study too, once
        open_ = {q.get("from") for q in p.d3d_settings.get("eq_review") or []}
        doubt = [i for i in sess.items if not i.include and i.note.startswith("check: is it equipment?")]
        rows = CS.not_there([CS.question(i) for i in doubt if i.id in open_ or i.id not in last.get("asked", [])], p.equipment)
        p.d3d_settings["eq_review"] = [q for q in p.d3d_settings.get("eq_review") or [] if not q.get("from")] + rows
        now["asked"], now["doubt"] = [i.id for i in doubt], len(rows)
        return n, ask, [q["tag"] or q["words"][:30] for q in left if not auto or q["item"] not in last.get("left", [])]

    def zones_round(self) -> int:
        """Zones round everything that stands in no zone."""
        from ..core import cad_study as CS
        from ..core import streams as ST
        n = len(CS.zones_round(self.p, self._process()))
        if not n:
            raise ValueError("Everything is in a zone already.")
        ST.update(self.p)
        self.dirty = True
        return n

    def _graph(self, sess):
        """The snap graph of the open drawing (kept by the drawing workspace), None without one."""
        ds = self.drawing_state
        try:
            return ds.trace_graph(purpose="snap") if ds is not None and ds.s is sess else None
        except (ValueError, OSError):
            return None

    def auto_cad(self, sess, d: dict) -> dict:
        """Zones, equipment, obstacles and leak sources from the open drawing: the model the engineer traced when there
        is one, else what the program recognises in the drawing."""
        import copy

        from ..core import cad_convert as K
        from ..core import cad_study as CS
        from ..core import progress as PG
        p, proc = self.p, CS.ProcessData(**{k: v for k, v in d.items() if k in CS.ProcessData.__dataclass_fields__})
        mine = [i for i in sess.items if i.include and not i.candidate and i.kind not in K.REF_KINDS]
        if mine:
            self.from_drawing(sess, {"leaks": True})
            items, model = mine, sess
        else:
            model = copy.deepcopy(sess)
            K.recognise(model, self._graph(sess))
            items = [i for i in model.items if i.include]
        pipes = bool(mine) and any(r.source == "drawing" for r in p.pipe_runs)
        with PG.to(None):                    # the study changes from here on: Cancel is over
            r = CS.auto_from_cad(p, proc, items, sess.roles, keep_pipes=pipes, texts=K.local_texts(sess, 10 ** 9), areas=K.drawn_areas(sess),
                                 found=None if mine else model.found, leaks=None if mine else model.leaks, graph=self._graph(sess))
        if not (r.equipment or r.runs):
            raise ValueError("No pipes or equipment were found in the drawing. Give the layers a role (piping / equipment) in the "
                             "Drawing workspace, or trace the equipment there, then try again.")
        if not mine:  # what stands in the way of the detectors, with its real shape
            p.obstacles = [o for o in p.obstacles if not o.name.startswith("[auto] ")]
            by, kids = K._family(model)
            eq = [e for e in p.equipment if e.notes.startswith("auto from CAD: outline")]
            for it in items:
                if it.kind in ("pipe", "run", "valve") or it.cls == "structure" or model.roles.get(it.layer, "auto") == "auto":
                    continue
                F = it.footprint()
                x0, y0, x1, y1 = min(q[0] for q in F), min(q[1] for q in F), max(q[0] for q in F), max(q[1] for q in F)
                if it.cls == "building" and any(x0 <= e.x + e.length / 2 <= x1 and y0 <= e.y + e.width / 2 <= y1 for e in eq):
                    continue  # a wall or bund drawn around equipment, not a closed block
                for o in obstacles_of(it, by, kids, model.options()):
                    o.name = o.name.replace("[drw] ", "[auto] ", 1)
                    p.obstacles.append(o)
        from ..core import streams as ST
        s = ST.of(proc.fluid, p, pressure_psig=round(proc.psig, 1), temp_c=proc.temp_c, h2s_ppm=proc.h2s_ppm, tox_gas=proc.tox_gas)
        m = ST.main(p)
        if m is not None and m.fluid == s.fluid:       # keep the name and the flash / boiling points typed by the engineer
            s.name, s.flash_point_c, s.nbp_c = m.name, m.flash_point_c, m.nbp_c
        ST.set_main(p, s)
        for e in p.equipment:
            if e.notes.startswith("auto from CAD") and e.stream is None:
                k = (((p.d3d_settings.get("drawing") or {}).get("last") or {}).get("eq_vals", {}).get(e.id[4:]) or {}).get("stream", "")
                if k and (q := next((q for q in p.streams[1:] if q.id == k), None)) is not None:
                    for f in ST.FIELDS:
                        setattr(e, f, getattr(q, f))
                    ST.follow(e, q, k)
                else:
                    ST.follow(e, s)
        p.info.inputs_available.setdefault("plot", True)
        made = ST.split(p, [e for e in p.equipment if e.notes.startswith("auto from CAD")])
        if made:
            r.notes.append("Streams made from the texts of the drawing: " + ", ".join(q.name for q in made)
                           + ". They still have the pressure, temperature and H2S of the main stream: set them once in the fluids of the study.")
        ST.update(p)
        from ..core.workflow import READ_WITH
        p.d3d_settings["read_with"] = READ_WITH
        self.dirty = True
        return asdict(r)

    def recheck(self, sess) -> dict:
        """The equipment of the study against what the recognition of today reads from the same drawing; nothing is changed."""
        import copy

        from ..core import streams as ST
        p, m = self.p, ST.main(self.p)
        t = Study(self.workdir)
        t.p = copy.deepcopy(p)
        t.p.zones, t.p.equipment, t.p.obstacles, t.p.leak_sources, t.p.detectors, t.p.fittings, t.p.pipe_runs = [], [], [], [], [], [], []
        t.p.d3d_settings = {k: v for k, v in p.d3d_settings.items() if k not in ("drawing", "eq_review", "eq_left")}
        t.drawing_state = self.drawing_state
        t.auto_cad(sess, {"fluid": m.fluid, "pressure": m.pressure_psig / 14.5038, "temp_c": m.temp_c, "h2s_ppm": m.h2s_ppm, "tox_gas": m.tox_gas} if m else {})
        mid = lambda e: (e.x + e.length / 2, e.y + e.width / 2)  # noqa: E731
        rows = []
        for n in t.p.equipment:
            if n.tag == "PIPING":
                continue
            x, y = mid(n)
            o = next((e for e in p.equipment if e.tag == n.tag), None) or next((e for e in p.equipment if e.tag != "PIPING" and e.x <= x <= e.x + e.length and e.y <= y <= e.y + e.width
                                                                               and max(e.length, e.width) < 2 * max(n.length, n.width)), None)
            if o is None:
                rows.append({"what": "new", "tag": n.tag, "eq": asdict(n), "id": ""})
            elif o.eq_type != n.eq_type or o.fluid != n.fluid or abs(o.pressure_psig - n.pressure_psig) > 1:
                rows.append({"what": "other", "tag": o.tag, "id": o.id, "was": [o.eq_type, o.fluid, _r(o.pressure_psig, 1)], "eq": asdict(n)})
        ids = {q.id for q in p.streams}
        for r in rows:                                     # a stream of the copy does not exist here: the values are its own
            if r["eq"].get("stream") and r["eq"]["stream"] not in ids:
                r["eq"].update(stream=None, own=[])
        return {"rows": rows}

    def drawing_link(self) -> dict:
        """Is the study still the same as the drawing it was filled from, and the Detect3D results still valid?"""
        from ..core import cad_convert as K
        ln = self.p.d3d_settings.get("drawing") or {}
        res = self.p.d3d_settings.get("results_sig")
        s = getattr(self.drawing_state, "s", None)
        same = bool(ln and s is not None and _same_file(s.source, ln.get("source")))
        sig = K.signature(s) if same else ln.get("sig")
        drawn = not ln and s is not None and (bool(getattr(s, "zones", None)) or any(i.include and not i.candidate and i.kind not in K.REF_KINDS for i in getattr(s, "items", ())))
        return {"linked": same, "changed": same and (sig != ln.get("sig") or _waiting(s) != ln.get("wait", _waiting(s))), "fresh": drawn,
                "missing": self.missing_drawing(),
                "results_stale": bool(self.p.d3d_results and res and ln and res != sig)}

    def missing_drawing(self) -> str:
        """Path of the study's drawing when the file is not there any more."""
        src = getattr(self.drawing_state, "pending", "")
        return src if src and not os.path.exists(src) else ""

    def _results_in(self):
        """Results were imported now: remember which geometry they belong to."""
        ln = self.p.d3d_settings.get("drawing")
        if ln:
            self.p.d3d_settings["results_sig"] = ln.get("sig")

    @staticmethod
    def _write(o, vals: dict, was: dict | None, force=(), edited=None, name=""):
        """Set the fields that changed in the drawing since the last copy; the engineer's own edits stay (``edited`` collects the names)."""
        if edited is not None and was is not None and any(k in SHAPE_F and was.get(k) == v and getattr(o, k) != v for k, v in vals.items()):
            edited.append(name)
        for k, v in vals.items():
            if was is None or k in force or was.get(k) != v:
                setattr(o, k, v)

    def _zones_from_drawing(self, sess, last, now, auto, hard=(), edited=None) -> int:
        """Zones / null-zones drawn on the plan: created or updated by their drawing id (ranking data is kept)."""
        from ..core.model import NullZone, Zone
        from ..core import zone_rules as ZR
        from ..core import cad_convert as K
        from ..core import surface_graph as SG
        from dataclasses import replace
        p, n = self.p, 0
        rect = ("x0", "y0", "x1", "y1")
        K.zone_issues(sess)                         # gives every null-zone its parent zone
        rooms = [i for i in sess.items if i.include and not i.candidate and i.kind == "prism" and (i.params or {}).get("enclosure")]
        for z in sorted(sess.zones, key=lambda q: q.get("kind") == "null"):     # parents first
            zid = str(z.get("id") or "")
            if not zid:
                continue
            null = z.get("kind") == "null"
            lst = p.null_zones if null else p.zones
            o = next((q for q in lst if q.id == "drw-" + zid), None)
            was = last.get(zid) if o is not None else None
            if o is None and auto and zid in last:  # deleted in the study
                now[zid] = last[zid]
                continue
            if o is None:
                o = NullZone(id="drw-" + zid) if null else Zone(id="drw-" + zid)
                if not null:
                    o.hazards = z.get("hazards", "all")
                lst.append(o)
            vals = {k: _r(float(z[k])) for k in rect}
            if z.get("name"):
                vals["name"] = z["name"]
            vals.update({"z0": float(z.get("z0", 0)), "z1": float(z.get("z1", 3))} if null else
                        {"floor_z": float(z.get("z0", 0)), "ceiling_z": float(z.get("z1", 6))})
            if not null:
                hz = z.get("hazards", "all")
                room = next((i for i in rooms if SG.pip((vals["x0"] + vals["x1"]) / 2, (vals["y0"] + vals["y1"]) / 2, i.pts)), None)
                if room is not None:
                    vals["indoor"] = room.params["enclosure"] != "open"
                if z.get("grade"):
                    vals["grade_override"] = {h: z["grade"] for h in (HAZ if hz == "all" else (hz,))}
                if hz == "gas" and z.get("auto_h"):   # heavy gas: low zone, light gas: up to the roof
                    q = replace(o, **vals)
                    p.zones[p.zones.index(o)] = q
                    vr = ZR.gas_vertical(p, q)
                    p.zones[p.zones.index(q)] = o
                    if vr.basis != "none" and vr.z1 > vr.z0:
                        vals["floor_z"], vals["ceiling_z"] = vr.z0, vr.z1
                    if was and not hard and (o.floor_z, o.ceiling_z) != (was["floor_z"], was["ceiling_z"]):
                        vals["floor_z"], vals["ceiling_z"] = was["floor_z"], was["ceiling_z"]       # set by the engineer: not calculated again
            self._write(o, vals, was, hard, edited, o.name)
            now[zid] = vals
            if null:
                cx, cy = (o.x0 + o.x1) / 2, (o.y0 + o.y1) / 2
                home = next((q for q in p.zones if q.x0 <= cx <= q.x1 and q.y0 <= cy <= q.y1), None)
                drawn = "drw-" + str(z.get("parent") or "")
                if any(q.id == drawn for q in p.zones):
                    o.parent_id = drawn
                else:
                    o.parent_id = home.id if home else o.parent_id
            n += 1
        keep = {"drw-" + str(z.get("id")) for z in sess.zones}
        p.zones = [q for q in p.zones if not q.id.startswith("drw-") or q.id in keep]
        p.null_zones = [q for q in p.null_zones if not q.id.startswith("drw-") or q.id in keep]
        return n

    # ------------------------------------------------------------------ helpers for files
    @property
    def out_folder(self) -> str:
        """The folder the user chose for the files last time (kept between runs), "" = none or it is gone."""
        if self._folder is None:
            try:
                with open(os.path.join(self.workdir, "_folders.json"), encoding="utf-8") as fh:
                    self._folder = str(json.load(fh).get("out") or "")
            except (OSError, ValueError, AttributeError):
                self._folder = ""
        return self._folder if self._folder and os.path.isdir(self._folder) else ""

    def set_out_folder(self, path: str):
        """Files go here from now on; a folder that cannot be written is refused with a clear message."""
        path = os.path.abspath(path.strip().strip('"'))
        try:
            os.makedirs(path, exist_ok=True)
            t = os.path.join(path, f"_fg_{os.getpid()}.tmp")
            with open(t, "w"):
                pass
            os.remove(t)
        except OSError:
            raise ValueError(f"The folder cannot be written: {path}. Choose another one.") from None
        self._folder = path
        self.folders.add(path)
        try:
            with open(os.path.join(self.workdir, "_folders.json"), "w", encoding="utf-8") as fh:
                json.dump({"out": path}, fh, ensure_ascii=False)
        except OSError:
            pass
        return path

    def out_path(self, name: str) -> str:
        base = self.now or (os.path.dirname(self.path) if self.path else os.path.join(self.workdir, "outputs"))
        os.makedirs(base, exist_ok=True)
        return os.path.join(base, name)


def _overlap(a, b) -> float:
    """Shared part of two plan boxes, 0 .. 1 of both together."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h)


def _waiting(sess) -> list:
    """The suggested leak sources of the drawing: not part of its signature, but the study shows them."""
    from ..core import cad_convert as K
    return [[k.tag, round(k.x, 3), round(k.y, 3)] for k in sess.leaks if K.leak_state(k) == "pending"]


def _fitting_kind(key: str) -> str:
    """The kind of a library item that belongs to the pipes (valve, flange, reducer ...), '' = anything else."""
    from ..core.type_registry import REGISTRY
    t = REGISTRY.get(key)
    if t is None or t.place == "path" or t.category not in ("Valves", "Piping", "Piping specials") or t.cls != "pipe" and t.category != "Valves":
        return ""
    return "valve" if t.category == "Valves" else key if key in ("flange", "reducer", "tee", "elbow") else "fitting"


def obstacles_of(it, by=None, kids=None, opts=None) -> list:
    """Study obstacles with the real shape of a drawn item (the same solids as its 3D mesh). ``by`` / ``kids``: the items
    by id and the steps / pits cut into each (``cad_convert._family``)."""
    from ..core import assets as AS
    from ..core import cad_convert as K
    z0, z1 = it.zrange()
    if z1 - z0 <= 1e-6:
        return []
    name = f"[drw] {it.name} ({it.cls})"

    def boxed(x0, y0, x1, y1, z0, z1, nm=name, **kw):
        return Obstacle(name=nm, x=_r(x0), y=_r(y0), length=_r(x1 - x0), width=_r(y1 - y0), z0=_r(z0), z1=_r(z1),
                        blocks=AS.blocks(it, None, opts), **kw)

    def prism(rings, z0, z1, nm=name):
        xs, ys = [q[0] for q in rings[0]], [q[1] for q in rings[0]]
        x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
        if w <= 0 or h <= 0:
            return []
        fr = [[[round((q[0] - x0) / w, 6), round((q[1] - y0) / h, 6)] for q in r] for r in rings]
        plain = len(rings) == 1 and sorted(fr[0]) == [[0, 0], [0, 1], [1, 0], [1, 1]]
        return [boxed(x0, y0, x0 + w, y0 + h, z0, z1, nm, **({} if plain else {"shape": "prism", "rings": fr}))]
    if it.kind == "prism":
        return [o for b in K.prism_bodies(it, by, kids) for o in prism(*b)]
    if it.kind == "asset":
        sh, _ = AS.safe_shape(it)
        if sh is None:
            return []
        on, off = AS.split_parts(it, sh, opts)
        lo, hi = type(sh)(on or off).bounds()
        w, h = hi[0] - lo[0], hi[1] - lo[1]
        if min(w, h) <= 1e-6:
            return []
        o = boxed(lo[0], lo[1], hi[0], hi[1], lo[2], hi[2], shape="asset")
        o.rings = [[[round((q[0] - lo[0]) / w, 5), round((q[1] - lo[1]) / h, 5)] for q in r] for r in sh.outline]
        o.blocks = bool(on)
        o.asset = {k: getattr(it, k) for k in ("asset", "params", "x", "y", "z", "rot", "flip", "path", "closed", "pts", "holes")
                   if getattr(it, k)}
        o.asset.update(occ=AS.occ_of(it), policy=AS.policy_of(it, opts))
        return [o]
    if it.kind == "vcyl":
        return [boxed(it.x - it.r, it.y - it.r, it.x + it.r, it.y + it.r, z0, z1, shape="tube", r=it.r,
                      axis=[[0.5, 0.5, 0], [0.5, 0.5, 1]])]
    if it.kind == "sphere":
        return [boxed(it.x - it.r, it.y - it.r, it.x + it.r, it.y + it.r, z0, z1, shape="sphere")]
    if it.kind == "valve":
        return [boxed(it.x - it.lx / 2, it.y - it.ly / 2, it.x + it.lx / 2, it.y + it.ly / 2, z0, z1)]
    out, P = [], it.run_path() if it.kind == "run" else [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)]
    r = it.od / 2
    for k, (a, b) in enumerate(zip(P[:-1], P[1:])):
        L = math.dist(a, b)
        if L < 1e-3 or r <= 0:
            continue
        e = [max(r * math.sqrt(max(0.0, 1 - ((b[i] - a[i]) / L) ** 2)), 1e-4) for i in range(3)]
        lo = [min(a[i], b[i]) - e[i] for i in range(3)]
        hi = [max(a[i], b[i]) + e[i] for i in range(3)]
        ax = [[round((q[i] - lo[i]) / (hi[i] - lo[i]), 6) for i in range(3)] for q in (a, b)]
        out.append(boxed(lo[0], lo[1], hi[0], hi[1], lo[2], hi[2], name if len(P) == 2 else f"[drw] {it.name}-{k + 1}",
                         shape="tube", r=round(r, 4), axis=ax))
    return out


def _safe(s: str) -> str:
    import re
    return re.sub(r"[^\w\-. ]+", "_", s or "FG_Mapping").strip() or "FG_Mapping"


# ============================================================================ request dispatcher
def _same_file(now: str, was: str) -> bool:
    """The drawing of the study, also after the folder was moved."""
    now, was = str(now or ""), str(was or "")
    if not now or not was:
        return False
    return os.path.abspath(now) == os.path.abspath(was) or (not os.path.exists(was) and re.split(r"[\\/]", now)[-1].lower() == re.split(r"[\\/]", was)[-1].lower())


def _drawing_of(st: Study, tool):
    """The drawing tool shows the drawing of this study, or none: never the plan of the study before."""
    if tool is None:
        return
    src = (st.p.d3d_settings.get("drawing") or {}).get("source") or (st.p.cad or {}).get("source") or st.p.d3d_settings.get("plan") or ""
    if tool.s is not None and _same_file(tool.s.source, src):
        return
    tool.close_drawing(src)


def handle(st: Study, drawing_state, method: str, path: str, d: dict):
    """Returns a JSON-able object. Raises ValueError for user errors."""
    from ..core import detect3d as D3
    from ..core import d3d_native as N
    p = st.p
    with st.lock:
        st.now = st.set_out_folder(d["dir"]) if d.get("dir") else ""
        if path == "/study/state":
            return st.state(with_refs=True)
        if path == "/study/progress":
            return st.progress
        if path == "/study/project":  # whole project from the page
            was, st.p = st.p, Project.from_dict(d["project"])
            stamp_scenarios(was, st.p, st.answers, bool(d.get("undone")))
            R.use_own(st.p.library)
            from ..core import streams as ST
            ch = ST.update(st.p)                   # what follows from the fluids and the pipes: the page takes it over
            st.dirty = True
            st.autosave()
            return {**st.state(), "patched": ch}
        if path == "/study/new":
            st.set_project(st.with_default(Project()))
            _drawing_of(st, drawing_state)
            return st.state(with_refs=True)
        if path == "/study/default_flame":
            n = str(d.get("name") or "")
            if n and n not in R.FLAME_DETECTOR_LIBRARY:
                raise ValueError("This detector is not in the list")
            st.own_default({"name": n, "own": next((x for x in p.library.get("detectors", []) if x.get("name") == n), None)} if n else {})
            return {"refs": st.refs()}
        if path == "/study/demo":
            from ..core.examples import well_bay_demo
            st.set_project(well_bay_demo(), dirty=True)
            _drawing_of(st, drawing_state)
            return st.state(with_refs=True)
        if path == "/study/open":
            fp = (d.get("path") or "").strip().strip('"')
            if not fp:
                fp = native.open_file("Open study", [("F&G study", "*.fgs;*.json")], st.workdir) or ""
                if not fp:
                    return {"cancelled": True}
            st.set_project(Project.load(fp), fp)
            _drawing_of(st, drawing_state)
            st.autosave()
            return st.state(with_refs=True)
        if path == "/study/save":
            fp, asked = (d.get("path") or "").strip().strip('"') or st.path, False
            if not fp or d.get("as"):
                fp = native.save_file("Save study as", [("F&G study", "*.fgs")],
                                      st.path or os.path.join(st.workdir, _safe(p.info.name) + ".fgs"), "fgs")
                if fp is None:
                    fp = os.path.join(st.workdir, _safe(p.info.name) + ".fgs")
                else:
                    asked = True                      # the dialog of the system asks before it replaces a file
                if not fp:
                    return {"cancelled": True}
            if not fp.lower().endswith((".fgs", ".json")):
                fp += ".fgs"
            if os.path.exists(fp) and not asked and not d.get("overwrite") and (not st.path or os.path.abspath(fp) != os.path.abspath(st.path)):
                return {"exists": fp}
            os.makedirs(os.path.dirname(os.path.abspath(fp)), exist_ok=True)
            plan = getattr(drawing_state, "s", None)
            if plan is not None and not p.d3d_settings.get("drawing") and not p.cad:      # a plan that was only drawn over
                p.d3d_settings["plan"] = plan.source
            p.save(fp)
            st.path, st.dirty = fp, False
            st.autosave()
            return {"saved": fp, **st.state()}
        if path == "/study/upload":  # .fgs content from the browser
            st.set_project(Project.from_dict(d["project"]), "", True)
            _drawing_of(st, drawing_state)
            return st.state(with_refs=True)
        if path == "/study/coverage":
            return st.coverage(d["zone"], d["hazard"], d.get("level"), d.get("detectors"), d.get("null_zones"))
        if path == "/study/overview":  # coverage of all zones + the checks that need it
            st.coverage_all()
            return {"derived": st.derived()}
        if path == "/study/auto_layout":
            return st.auto_layout(d)
        if path == "/study/application":
            from ..core import applications as APP
            linked = bool(p.d3d_settings.get("drawing") or p.d3d_settings.get("plan") or p.cad or p.zones)      # a drawing opened just now, for this study, stays
            st.set_project(st.with_default(APP.build(d["key"], d.get("options"))), dirty=True)
            if linked:
                _drawing_of(st, drawing_state)
            st.autosave()
            return st.state(with_refs=True)
        if path == "/study/optimise":
            return st.optimise(d)
        if path == "/study/decision":
            p.decisions.append(UserDecision(**{k: v for k, v in d.items() if k in ("zone", "topic", "choice", "why", "ref")}))
            st.dirty = True
            return st.state()
        if path == "/study/effectiveness":
            from ..core.effectiveness import case_coverage, evaluate, study_arch
            out = []
            if d.get("confirm"):
                confirm_scenarios(p, d["confirm"])
                st.dirty = True
                st.autosave()
            for c in p.effectiveness:
                cov = case_coverage(p, c)
                er = evaluate(c, cov, d.get("arch") or study_arch(p))
                out.append({"id": c.id, "mapped": _r(case_coverage(p, replace(c, use_mapping_coverage=True)) if not c.use_mapping_coverage else cov), **{k: (v if not isinstance(v, float) else float(f"{v:.6g}"))
                                           for k, v in asdict(er).items()}})
            from ..core.coverage import scenario_coverage
            sc = {}
            for z in p.zones:
                sc[z.id] = {h: {"one": scenario_coverage(ss, "1ooN"), "two": scenario_coverage(ss, "2ooN"), "state": scenario_state(p, z, h)}
                            for h in ("gas", "toxic") for ss in [scenarios_of(p, z, h)] if ss}
            return {"cases": out, "scenarios": sc}
        # ---------------------------------------------------------------- Detect3D
        if path == "/study/scene3d":           # the plant, the detectors on their supports and what they cover, for the 3D view
            from ..core import detector3d as T3
            from ..core.live import _make
            return T3.scene(p, None if d.get("detectors") is None else [_make(Detector, q) for q in d["detectors"]], str(d.get("have") or ""), d.get("known") or {}, d.get("plant", True))
        if path == "/study/d3d/export":
            what = d.get("what", "handover")
            nm = _safe(p.info.doc_no or p.info.name)
            if what == "handover":
                f = D3.export_handover(p, st.out_path(nm + "_Detect3D_handover.xlsx"))
            elif what == "csv":
                f = D3.export_detectors_csv(p, st.out_path(nm + "_detectors.csv"))
            elif what == "dxf":
                from ..core import cad_export as CX
                f = st.out_path(nm + "_detectors.dxf")
                CX.export_detectors(p, f, include_leaks=True)
            elif what == "sheets":
                from ..core import cad_export as CX
                f = st.out_path(nm + "_FG_layout.dxf")
                CX.export_sheets(p, f)
            elif what == "model3d":
                from ..core import cad_export3d as C3
                f = st.out_path(nm + "_FG_3D_layout.dxf")
                C3.export_3d(p, f, fov=d.get("fov", True), gas=d.get("gas", True))
            else:
                raise ValueError("unknown export")
            if d.get("open"):
                native.open_path(f)
            return {"file": f}
        if path == "/study/d3d/volume":        # what Detect3D should give with the null-zones of the hand-over, for the crowded zones
            from ..core.coverage import handed_over, handover_parts
            cov, sig = st.coverage_all(), st._cov_sig()
            for z in p.zones:
                got = handover_parts(p, z)
                own = {h: v for h, _o, v in handed_over(p, z, sig)} if got[0].nulls or len(got) > 1 else {}
                for h in ("fire", "gas", "toxic"):
                    if f"{z.id}|{h}" in cov:
                        cov[f"{z.id}|{h}"].update(hand=_r(own[h]) if h in own else None, parts=len(got), nulls=sum(len(q.nulls) for q in got))
            return {"derived": st.derived()}
        if path == "/study/d3d/headers":
            return {"det": D3.headers(p, D3.DET_FIELDS), "cov": D3.headers(p, D3.COV_FIELDS)}
        if path == "/study/d3d/scan":
            paths = d.get("paths") or []
            if not paths:
                paths = native.open_file("Detect3D export files", [("Excel", "*.xlsx;*.xls;*.xlsm;*.csv")],
                                         st.workdir, multi=True) or []
            if not paths:
                return {"cancelled": True}
            s = N.scan(paths, p)
            st.pending_scan = s
            seen, tot = N.targets_summary(s.targets)
            return {"files": s.files, "version": N.version_str(s.version), "azimuth": N.azimuth_convention(s.version),
                    "project_name": s.project_name, "detectors": [asdict(x) for x in s.detectors],
                    "coverage": [{"row": asdict(r), "zone_id": zid} for r, zid, _f in s.coverage],
                    "targets": [seen, tot], "warnings": s.warnings}
        if path == "/study/d3d/apply":
            if st.pending_scan is None:
                raise ValueError("Scan the Detect3D files first.")
            zc = {(c["hazard"], c["d3d_zone"]): c["zone_id"] for c in d.get("zone_choice", [])}
            hc = {(c["hazard"], c["d3d_zone"]): c["as"] for c in d.get("zone_choice", []) if c.get("as")}
            counts = N.apply(p, st.pending_scan, zc, d.get("layout_mode", "merge"), hazard_choice=hc)
            st._results_in()
            st.pending_scan = None
            st.dirty = True
            return {"counts": counts, **st.state()}
        if path == "/study/table/read":
            fp = d.get("path") or native.open_file("Table", [("Excel / CSV", "*.xlsx;*.xls;*.xlsm;*.csv")], st.workdir) or ""
            if not fp:
                return {"cancelled": True}
            sheets = D3.sheet_names(fp)
            hdr, rows = D3.read_table(fp, d.get("sheet") or (sheets[0] if sheets else None))
            fields = D3.DET_FIELDS if d.get("what") == "detectors" else D3.COV_FIELDS
            return {"path": fp, "sheets": sheets, "header": hdr, "rows": rows[:2000], "n": len(rows),
                    "guess": D3.guess_mapping(hdr, fields), "fields": [list(f) if isinstance(f, (list, tuple)) else f
                                                                      for f in fields]}
        if path == "/study/table/import":
            from ..core.integrity import store
            hdr, rows = D3.read_table(d["path"], d.get("sheet"))
            skipped: list = []
            if d["what"] == "detectors":
                dets = D3.import_detectors(p, rows, d["mapping"])
                n = N.merge_detectors(p, dets, keep_optics=d["mapping"].get("range") is None)
            else:
                res = D3.import_coverage(p, rows, d["mapping"], d.get("hazard", "fire"), d["path"], d.get("method", "geographic"), skipped)
                n = store(p, res)
                st._results_in()
            st.dirty = True
            return {"imported": n, "skipped": skipped, **st.state()}
        # ---------------------------------------------------------------- reports
        if path in ("/study/report/word", "/study/report/register"):
            from ..core.report import build_report, export_register_xlsx
            nm = _safe(p.info.doc_no or p.info.name)
            if path.endswith("word"):
                f = st.out_path(nm + "_FG_Mapping_Report.docx")
                imgs = p.d3d_settings.get("images", []) if d.get("images", True) else []
                build_report(p, f, bool(d.get("maps", True)), imgs)
            else:
                f = st.out_path(nm + "_Register.xlsx")
                export_register_xlsx(p, f)
            if d.get("open"):
                native.open_path(f)
            return {"file": f}
        if path == "/study/report/template/inspect":
            from ..core import report_template as RT
            fp = d.get("path") or native.open_file("Company Word template", [("Word", "*.docx")], st.workdir) or ""
            if not fp:
                return {"cancelled": True}
            info = RT.inspect(fp)
            stt = p.d3d_settings.setdefault("report_template", {})
            stt.update(path=fp, mapping=[list(r) for r in RT.suggest_mapping(info, p)], remove=[],
                       header_images=[asdict(h) for h in info.header_images])
            st.dirty = True
            return {"template": stt, "texts": info.texts, **st.state()}
        if path == "/study/report/template/build":
            from ..core import report_content as RC, report_template as RT
            stt = p.d3d_settings.get("report_template", {})
            if not stt.get("path") or not os.path.exists(stt["path"]):
                raise ValueError("Choose the company Word template first.")
            out = st.out_path(_safe(p.info.doc_no or p.info.name) + "_Report.docx")
            opt = RT.TemplateOptions(mapping=[tuple(m) for m in stt.get("mapping", []) if m and m[0]],
                                     remove_header_images=[tuple(x) for x in stt.get("remove", [])],
                                     cover_image=stt.get("cover", ""), page_offset=int(stt.get("offset", 1)))
            imgs = p.d3d_settings.get("images", []) if d.get("images", True) else []
            r = RT.build(stt["path"], RC.blocks(p, imgs, bool(d.get("screen_maps"))), out, opt)
            if d.get("open"):
                native.open_path(out)
            return {"file": out, "result": {k: v for k, v in r.items() if isinstance(v, (int, float, str, bool))}}
        if path == "/study/from_drawing":
            sess = drawing_state.ready() if drawing_state is not None else None
            n = st.from_drawing(sess, d)
            st.autosave()
            return {"synced": n, **st.state()}
        if path == "/study/zones_round":
            n = st.zones_round()
            st.autosave()
            return {"made": n, **st.state()}
        if path == "/study/drawing_link":
            return st.drawing_link()
        if path == "/study/recheck":
            if drawing_state is None or drawing_state.ready() is None:
                raise ValueError("Open the drawing of this study in the Drawing workspace first, then compare.")
            return st.recheck(drawing_state.s)
        if path == "/study/auto_cad":
            if drawing_state is None or drawing_state.ready() is None:
                raise ValueError("Open the drawing in the Drawing workspace first (it gives the study its DXF, units, "
                                 "window and origin).")
            if not p.cad:
                p.cad = dict(drawing_state.s.settings)
            r = drawing_state.long(lambda: st.auto_cad(drawing_state.s, d))
            return {"cancelled": True} if r is None else {"auto": r, **st.state()}
        if path == "/study/pick":  # native dialog helper for the page
            kind = d.get("kind", "open")
            flt = [tuple(x) for x in d.get("filters", [])] or None
            if kind == "folder":
                r = native.pick_folder(d.get("title", "Folder"), d.get("initial") or st.out_folder)
            elif kind == "save":
                r = native.save_file(d.get("title", "Save"), flt, d.get("initial", ""))
            else:
                r = native.open_file(d.get("title", "Open"), flt, d.get("initial", ""), bool(d.get("multi")))
            return {"path": r, "native": r is not None}
        if path == "/study/open_path":
            return {"opened": native.open_path(d["path"])}
        raise KeyError(path)
