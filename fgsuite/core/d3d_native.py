"""Import of native Detect3D Excel exports (schemas observed in Detect3D v2.54).

Every Detect3D export workbook starts with a ``Cover Sheet`` (title, Project, Time, Date, D3D Version) followed by
data sheets. Recognised exports:

* Flame detector layout   - sheet ``Layout Data``
      Name, Comments, Group, Manufacturer, Model, Description, X, <unit>, Y, <unit>, Z, <unit>,
      Azimuth, deg, Declination, deg
* Gas detector layout     - sheet ``Open-Path Layout Data`` (and point-gas sheets ending in ``Layout Data``)
      Name, Comments, Group, Type, High Alarm Setting, Low Alarm Setting, X1.., Y1.., Z1.., X2.., Y2.., Z2..
* Flame / gas coverage    - ``<Flame|Gas> Coverage by Risk Grade`` / ``... by Subzone``
      <Fire|Gas> Zone, Zero (0ooN), 1 or more (>= 1ooN), 2 or more (>= 2ooN), 3 or more (>= 3ooN)
      zone total row, then "  - Grade A/B/C" rows; fractions 0-1
* Target results          - sheet ``Target Data``: matrix, first column = detector, header = target names, YES/NO

Angle convention: Detect3D < 2.60 measures azimuth counter-clockwise from East (+X); >= 2.60 clockwise from North.
Declination is positive downwards. The version is read from the Cover Sheet of each workbook.

Nothing here is project specific: zone names, detector names, units and fluids all come from the files.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace

from openpyxl import load_workbook

from . import refdata as R
from .model import Detect3DResult, Detector, Project, TargetResult

UNIT_TO_M = {"meters": 1.0, "metres": 1.0, "meter": 1.0, "m": 1.0, "millimeters": 0.001, "millimetres": 0.001,
             "mm": 0.001, "centimeters": 0.01, "cm": 0.01, "feet": 0.3048, "ft": 0.3048, "inches": 0.0254, "in": 0.0254}
CONVENTION_SWITCH = (2, 60)  # first version measuring azimuth clockwise from North


# ----------------------------------------------------------------------------- version & angles
def parse_version(text) -> tuple | None:
    """'Version 2.54 (64-bit)' -> (2, 54). A one-digit minor ('2.6') is read as 2.60."""
    m = re.search(r"(\d+)\.(\d+)", str(text or ""))
    if not m:
        return None
    major, minor = m.group(1), m.group(2)
    mi = int(minor) * 10 if len(minor) == 1 else int(minor[:2])
    return int(major), mi


def version_str(v: tuple | None) -> str:
    return "" if not v else f"{v[0]}.{v[1]:02d}"


def azimuth_convention(version) -> str:
    """'ccw_east' for Detect3D < 2.60, 'cw_north' for >= 2.60 (version as tuple or string)."""
    v = version if isinstance(version, tuple) else parse_version(version)
    if not v:
        return "ccw_east"
    return "cw_north" if v >= CONVENTION_SWITCH else "ccw_east"


def d3d_azimuth_to_pan(az: float, version) -> float:
    """Detect3D azimuth -> suite pan (degrees CCW from +X/East)."""
    return az % 360.0 if azimuth_convention(version) == "ccw_east" else (90.0 - az) % 360.0


def pan_to_d3d_azimuth(pan: float, version) -> float:
    return pan % 360.0 if azimuth_convention(version) == "ccw_east" else (90.0 - pan) % 360.0


# ----------------------------------------------------------------------------- workbook reading
@dataclass
class Workbook:
    path: str
    kind: str  # flame_layout | gas_layout | flame_coverage | gas_coverage | targets | unknown
    title: str = ""
    project: str = ""
    version: tuple | None = None
    sheets: dict = field(default_factory=dict)  # name -> list of rows (trailing empties trimmed)

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


def _rows(ws) -> list:
    out = []
    for r in ws.iter_rows(values_only=True):
        r = list(r)
        while r and (r[-1] is None or str(r[-1]).strip() == ""):
            r.pop()
        if r:
            out.append(r)
    return out


def _cover(rows) -> tuple[str, str, tuple | None]:
    title, project, version = "", "", None
    for r in rows:
        cells = [c for c in r if c not in (None, "")]
        if not cells:
            continue
        key = str(cells[0]).strip().lower()
        val = str(cells[1]).strip() if len(cells) > 1 else ""
        if key.startswith("project"):
            project = val
        elif "version" in key:
            version = parse_version(val)
        elif len(cells) == 1 and not title:
            title = str(cells[0]).strip()
    return title, project, version


def classify(sheetnames: list, title: str = "") -> str:
    low = [s.lower() for s in sheetnames]
    t = title.lower()
    if "target data" in low:
        return "targets"
    if any(s.startswith("flame coverage") for s in low):
        return "flame_coverage"
    if any(s.startswith("gas coverage") for s in low):
        return "gas_coverage"
    if any(s.endswith("layout data") and s != "layout data" for s in low) or "gas detector" in t:
        return "gas_layout"
    if "layout data" in low:
        return "gas_layout" if "gas" in t else "flame_layout"
    return "unknown"


def read_workbook(path: str) -> Workbook:
    wb = load_workbook(path, data_only=True, read_only=True)
    sheets = {ws.title: _rows(ws) for ws in wb.worksheets}
    title, project, version = "", "", None
    for name, rows in sheets.items():
        if name.strip().lower() == "cover sheet":
            title, project, version = _cover(rows)
    return Workbook(path, classify(list(sheets), title), title, project, version, sheets)


# ----------------------------------------------------------------------------- helpers
def _norm(h) -> str:
    return re.sub(r"\s+", " ", str(h or "")).strip().lower()


def _header_index(rows: list, must: tuple) -> int:
    for i, r in enumerate(rows[:10]):
        hs = {_norm(c) for c in r}
        if all(any(m in h for h in hs) for m in must):
            return i
    return -1


def _col_map(header: list) -> dict:
    """Header cell -> (index, unit factor). 'X, meters' -> key 'x' factor 1.0."""
    out = {}
    for i, h in enumerate(header):
        name = _norm(h)
        unit = 1.0
        if "," in name:
            base, u = name.split(",", 1)
            u = u.strip()
            if u in UNIT_TO_M:
                unit = UNIT_TO_M[u]
            name = base.strip()
        out[name] = (i, unit)
    return out


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d+(?:\.\d+)?", str(v).replace(",", "."))
    return float(m.group(0)) if m else None


def _unit_of(v) -> str:
    m = re.search(r"-?\d+(?:\.\d+)?\s*\[?\s*([A-Za-z%.]+(?:\.[A-Za-z]+)?)", str(v or ""))
    return m.group(1) if m else ""


def _get(row, cmap, key, scale=False):
    if key not in cmap:
        return None
    i, f = cmap[key]
    v = row[i] if i < len(row) else None
    n = _num(v)
    return n * f if (n is not None and scale) else (n if scale else v)


# ----------------------------------------------------------------------------- layouts
def parse_layout(wb: Workbook) -> list[Detector]:
    dets = []
    ver = wb.version
    for sname, rows in wb.sheets.items():
        ls = sname.lower()
        if not ls.endswith("layout data"):
            continue
        hi = _header_index(rows, ("name",))
        if hi < 0:
            continue
        cmap = _col_map(rows[hi])
        open_path = "x1" in cmap
        for r in rows[hi + 1:]:
            name = str(_get(r, cmap, "name") or "").strip()
            if not name:
                continue
            d = Detector(tag=name, comments=str(_get(r, cmap, "comments") or ""),
                         group=str(_get(r, cmap, "group") or ""))
            if open_path:
                d.kind = "opgd"
                d.x, d.y, d.z = (_get(r, cmap, k, True) or 0.0 for k in ("x1", "y1", "z1"))
                d.x2, d.y2, d.z2 = (_get(r, cmap, k, True) or 0.0 for k in ("x2", "y2", "z2"))
            else:
                d.x, d.y, d.z = (_get(r, cmap, k, True) or 0.0 for k in ("x", "y", "z"))
            gtype = str(_get(r, cmap, "type") or "")
            if "azimuth" in cmap:  # flame detector
                d.kind = "flame"
                manu = str(_get(r, cmap, "manufacturer") or "").strip()
                model = str(_get(r, cmap, "model") or "").strip()
                d.model = " / ".join(x for x in (manu, model) if x) or "Detect3D flame detector"
                az = _num(_get(r, cmap, "azimuth"))
                dec = _num(_get(r, cmap, "declination"))
                d.pan_deg = round(d3d_azimuth_to_pan(az or 0.0, ver), 3)
                d.tilt_deg = -(dec or 0.0)  # declination positive down -> suite tilt negative down
            elif not open_path:
                toxic = any(k in gtype.lower() for k in ("toxic", "h2s", "co ", "so2", "nh3"))
                d.kind = "toxic" if toxic else "point_gas"
                d.model = gtype or ("Point toxic" if toxic else "Point gas")
            else:
                d.model = f"Open path ({gtype})" if gtype else "Open path"
            hi_a, lo_a = _get(r, cmap, "high alarm setting"), _get(r, cmap, "low alarm setting")
            if hi_a is not None or lo_a is not None:
                d.alarm_high, d.alarm_low = _num(hi_a), _num(lo_a)
                d.alarm_unit = _unit_of(hi_a) or _unit_of(lo_a)
            lib = R.FLAME_DETECTOR_LIBRARY.get(d.model)
            if d.kind == "flame" and lib:
                d.range_m, d.hfov, d.vfov, d.edge_factor = lib["range_m"], lib["hfov"], lib["vfov"], lib["edge_factor"]
            dets.append(d)
    return dets


# ----------------------------------------------------------------------------- coverage
@dataclass
class CoverageRow:
    hazard: str  # fire | gas
    zone: str  # Detect3D zone name
    grade: str  # "" for the zone total row, else "A", "B", "C", "A*"
    ge0: float | None  # Zero (0ooN)
    ge1: float | None
    ge2: float | None
    ge3: float | None
    sheet: str = ""


def in_percent(cells) -> bool:
    """Is a table of coverage figures written in percent? Decided for the whole table: a lone 1 in a percent table is 1 %."""
    cells = [c for c in cells if c is not None and str(c).strip()]
    return any("%" in str(c) for c in cells) or any((_num(c) or 0) > 1.0000001 for c in cells)


def parse_coverage(wb: Workbook) -> list[CoverageRow]:
    hazard = "fire" if wb.kind == "flame_coverage" else "gas"
    out = []
    for sname, rows in wb.sheets.items():
        if "coverage by" not in sname.lower():
            continue
        hi = _header_index(rows, ("zone", "zero"))
        if hi < 0:
            continue
        hdr = [_norm(c) for c in rows[hi]]

        def col(pred):
            return next((i for i, h in enumerate(hdr) if pred(h)), None)
        c0 = col(lambda h: "zero" in h or "0oon" in h)
        c1 = col(lambda h: "1oon" in h or h.startswith("1 or more"))
        c2 = col(lambda h: "2oon" in h or h.startswith("2 or more"))
        c3 = col(lambda h: "3oon" in h or h.startswith("3 or more"))
        cz = col(lambda h: "zone" in h) or 0  # tables may start in any column
        zone = ""
        cols = [c for c in (c0, c1, c2, c3) if c is not None]
        div = 100.0 if in_percent(r[c] for r in rows[hi + 1:] for c in cols if c < len(r)) else 1.0
        for r in rows[hi + 1:]:
            label = str(r[cz] if cz < len(r) and r[cz] is not None else "").rstrip()
            if not label.strip():
                continue
            m = re.match(r"^\s*-\s*grade\s+(\S+)", label, re.I)

            def val(c, r=r):
                n = _num(r[c]) if c is not None and c < len(r) else None
                return None if n is None else n / div
            if m:
                out.append(CoverageRow(hazard, zone, m.group(1).upper(), val(c0), val(c1), val(c2), val(c3), sname))
            else:
                zone = label.strip()
                out.append(CoverageRow(hazard, zone, "", val(c0), val(c1), val(c2), val(c3), sname))
    # "by Risk Grade" and "by Subzone" repeat the zone totals: keep one row per (zone, grade)
    seen, uniq = set(), []
    for c in out:
        k = (c.zone, c.grade)
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


# ----------------------------------------------------------------------------- targets
def parse_targets(wb: Workbook) -> list[TargetResult]:
    rows = wb.sheets.get("Target Data") or next((v for k, v in wb.sheets.items() if k.lower() == "target data"), [])
    if not rows:
        return []
    hdr = rows[0]
    c0 = next((i for i, h in enumerate(hdr) if str(h or "").strip()), 0)  # tables may start in any column
    family = "gas" if "gas" in str(hdr[c0]).lower() else "flame"
    cols = [(j, str(h).strip()) for j, h in enumerate(hdr) if j > c0 and str(h or "").strip()]
    targets = [TargetResult(name=n, family=family, source_file=wb.name) for _, n in cols]
    for r in rows[1:]:
        det = str(r[c0] if c0 < len(r) and r[c0] is not None else "").strip()
        if not det:
            continue
        for (j, _), t in zip(cols, targets):
            v = str(r[j] if j < len(r) and r[j] is not None else "").strip().upper()
            if v in ("YES", "Y", "TRUE", "1"):
                t.seen_by.append(det)
            elif v:
                t.not_seen_by.append(det)
    return targets


# ----------------------------------------------------------------------------- zone matching
def _tokens(s: str) -> set:
    return {t for t in re.split(r"[^0-9a-z؀-ۿ]+", s.lower()) if t}


def match_zone(project: Project, d3d_name: str, hazard: str) -> str:
    """Suite zone id for a Detect3D zone name: saved mapping, exact name, name contained, best token overlap."""
    return link_zone(project, d3d_name, hazard)[0]


def link_zone(project: Project, d3d_name: str, hazard: str) -> tuple[str, bool]:
    """(zone id or "", certain): only a link the user made before or the exact name is certain."""
    zm = project.d3d_settings.get("zone_map", {})
    key = f"{hazard}:{d3d_name}"
    if key in zm and project.zone(zm[key]):
        return zm[key], True
    low = d3d_name.strip().lower()
    for z in project.zones:
        if z.name.strip().lower() == low:
            return z.id, True
    return _similar_zone(project, d3d_name, low), False


def _similar_zone(project: Project, d3d_name: str, low: str) -> str:
    hits = [z for z in project.zones if z.name.strip() and z.name.strip().lower() in low]
    if len(hits) == 1:
        return hits[0].id
    tk = _tokens(d3d_name) - {"zone", "fire", "gas", "flame", "area"}
    best, score = "", 0
    for z in project.zones:
        s = len(tk & _tokens(z.name + " " + z.description))
        if s > score:
            best, score = z.id, s
    return best


def coverage_to_result(row: CoverageRow, zone_id: str, source: str, version: tuple | None) -> Detect3DResult:
    ge1, ge2 = row.ge1, row.ge2
    c0 = row.ge0 if row.ge0 is not None else (1.0 - ge1 if ge1 is not None else None)
    c2 = ge2
    c1 = (ge1 - ge2) if (ge1 is not None and ge2 is not None) else None
    return Detect3DResult(zone_id=zone_id, hazard=row.hazard, cov_0=c0, cov_1=c1, cov_2plus=c2, cov_3plus=row.ge3,
                          source_file=source, method="geographic", d3d_zone=row.zone, grade=row.grade,
                          d3d_version=version_str(version))


def pick_rows(rows: list[CoverageRow], project: Project) -> list[tuple[CoverageRow, str]]:
    """One row per Detect3D zone: the row of the matched suite zone's grade when that grade has volume,
    otherwise the zone total row."""
    out = []
    zones = list(dict.fromkeys((r.zone, r.hazard) for r in rows))  # ordered, unique
    for zname, hz in zones:
        zrows = [r for r in rows if r.zone == zname and r.hazard == hz]
        zid = match_zone(project, zname, hz)
        out.append((row_for(project, zrows, zid), zid))
    return out


def row_for(project: Project, zrows: list, zid: str, hazard: str = "") -> CoverageRow:
    """The row of one Detect3D zone that answers for a study zone. Detect3D maps toxic gas in a "Gas Mapping" zone, so the
    figures of a zone that maps only toxic gas in the study are its toxic coverage."""
    from .ranking import rank_zone
    chosen = next((r for r in zrows if r.grade == ""), zrows[0])
    z = project.zone(zid) if zid else None
    hz = hazard or ("toxic" if z and chosen.hazard == "gas" and z.hazards == "toxic" else chosen.hazard)
    if z:
        g = rank_zone(project, z)[hz].grade.replace("*", "")
        gr = next((r for r in zrows if re.split(r"[-\s]", r.grade.replace("*", ""))[0] == g), None)
        if gr is not None and gr.ge0 is not None and gr.ge0 < 1.0 - 1e-9:
            chosen = gr
    return chosen if chosen.hazard == hz else replace(chosen, hazard=hz)


# ----------------------------------------------------------------------------- whole import
@dataclass
class ImportSummary:
    files: list = field(default_factory=list)  # (file, kind, version str)
    version: tuple | None = None
    project_name: str = ""
    detectors: list = field(default_factory=list)  # parsed Detector objects
    coverage: list = field(default_factory=list)  # (CoverageRow, zone_id, file)
    rows: dict = field(default_factory=dict)  # Detect3D zone, fire | gas -> every row of it
    targets: list = field(default_factory=list)  # TargetResult
    warnings: list = field(default_factory=list)
    moved: list = field(default_factory=list)     # detectors of the study that stand or look elsewhere in the files


def scan(paths: list, project: Project) -> ImportSummary:
    """Read and interpret the files without changing the project."""
    s = ImportSummary()
    versions = set()
    cov_rows = []
    for p in paths:
        try:
            wb = read_workbook(p)
        except Exception as e:  # noqa: BLE001 - report and continue
            s.warnings.append(f"{os.path.basename(p)}: cannot be read ({e}).")
            continue
        s.files.append((wb.name, wb.kind, version_str(wb.version)))
        if wb.version:
            versions.add(wb.version)
        if wb.project and not s.project_name:
            s.project_name = wb.project
        if wb.kind in ("flame_layout", "gas_layout"):
            s.detectors += parse_layout(wb)
        elif wb.kind in ("flame_coverage", "gas_coverage"):
            cov_rows += [(r, wb.name) for r in parse_coverage(wb)]
        elif wb.kind == "targets":
            s.targets += parse_targets(wb)
        else:
            s.warnings.append(f"{wb.name}: not a recognised Detect3D export (sheets: {', '.join(wb.sheets)}).")
    if len(versions) > 1:
        s.warnings.append("Files come from different Detect3D versions: "
                          + ", ".join(version_str(v) for v in sorted(versions)) + ". The newest is used for angles.")
    s.version = max(versions) if versions else None
    cov_rows = _join_pieces(project, cov_rows, s.warnings)
    rows_only = [r for r, _ in cov_rows]
    src = {id(r): f for r, f in cov_rows}
    for r in rows_only:
        s.rows.setdefault((r.zone, r.hazard), []).append(r)
    files = {(r.zone, r.hazard): src[id(r)] for r in rows_only}
    s.coverage = [(r, zid, files.get((r.zone, r.hazard)) or files.get((r.zone, "gas"), "")) for r, zid in pick_rows(rows_only, project)]
    to_study_frame(project, s.detectors)
    taken = {}
    for r, zid, _ in s.coverage:
        if zid:
            if not link_zone(project, r.zone, "gas" if r.hazard == "toxic" else r.hazard)[1]:
                s.warnings.append(f"Detect3D zone '{r.zone}' was linked to '{project.zone(zid).name}' because the names look alike - check it.")
            if (zid, r.hazard) in taken:
                s.warnings.append(f"Detect3D zones '{taken[zid, r.hazard]}' and '{r.zone}' are both linked to '{project.zone(zid).name}' "
                                  f"({r.hazard}): only the last one would be kept.")
            taken[zid, r.hazard] = r.zone
        else:
            s.warnings.append(f"Detect3D zone '{r.zone}' ({r.hazard}) does not match any zone of the study - "
                              "choose the zone before applying.")
    _detector_warnings(s, project)
    return s


def _join_pieces(project: Project, cov_rows: list, warnings: list) -> list:
    """The rows of the pieces of a crowded zone (coverage.handover_parts) become the rows of the zone, weighted by volume."""
    from .coverage import handover_parts, part_weights
    for z in project.zones:
        names = {q.name.strip().lower(): i for i, q in enumerate(handover_parts(project, z))}
        if len(names) < 2:
            continue
        w, out, by = part_weights(project, z), [], {}
        for r, f in cov_rows:
            i = names.get(r.zone.strip().lower())
            if i is None:
                out.append((r, f))
            else:
                by.setdefault((r.hazard, f), {}).setdefault(i, []).append(r)
        for (hz, f), got in by.items():
            lost = [i + 1 for i in range(len(w)) if i not in got]
            if lost:
                warnings.append(f"'{z.name}' ({hz}) was handed over as {len(w)} zones; the results of part {', '.join(map(str, lost))} are missing, so it "
                                "is not imported. Run all of them, or export the hand-over again if the equipment changed since.")
                continue
            # the row of a piece that counts: of its grade when that grade has volume, else its total
            rows = [next((r for r in got[i] if r.grade and r.ge0 is not None and r.ge0 < 1 - 1e-9), next((r for r in got[i] if not r.grade), got[i][0]))
                    for i in range(len(w))]
            mean = lambda k: None if any(getattr(r, k) is None for r in rows) else sum(a * getattr(r, k) for a, r in zip(w, rows))  # noqa: E731, B023
            out.append((CoverageRow(hz, z.name, "", mean("ge0"), mean("ge1"), mean("ge2"), mean("ge3"), rows[0].sheet), f))
        cov_rows = out
    return cov_rows


def to_study_frame(project: Project, dets: list):
    """Layout exports are written in the coordinates of the Detect3D model: take the offset and rotation of the hand-over
    back. Lengths are metres and angles CCW from East already."""
    from .detect3d import Transform
    t = Transform.for_handover(project.d3d_settings)
    t.scale, t.angle, t.tilt = 1.0, "ccw_east", "neg_down"
    if not (t.dx or t.dy or t.dz or t.rot_deg):
        return
    for d in dets:
        d.x, d.y, d.z = (round(v, 3) for v in t.inv_xyz(d.x, d.y, d.z))
        if d.kind == "opgd":
            d.x2, d.y2, d.z2 = (round(v, 3) for v in t.inv_xyz(d.x2, d.y2, d.z2))
        if d.kind == "flame":
            d.pan_deg = round(t.inv_pan(d.pan_deg), 3)


def _apart(d, o) -> tuple[float, float]:
    """Distance (m) and difference of aim (deg) between two detectors of one kind."""
    turn = lambda a, b: abs((a - b + 180) % 360 - 180)  # noqa: E731
    far = max(abs(d.x - o.x), abs(d.y - o.y), abs(d.z - o.z))
    if d.kind == o.kind == "opgd":
        a = max(far, abs(d.x2 - o.x2), abs(d.y2 - o.y2), abs(d.z2 - o.z2))
        b = max(abs(d.x - o.x2), abs(d.y - o.y2), abs(d.z - o.z2), abs(d.x2 - o.x), abs(d.y2 - o.y), abs(d.z2 - o.z))
        far = min(a, b)                            # transmitter and receiver may be swapped
    return far, max(turn(d.pan_deg, o.pan_deg), abs(d.tilt_deg - o.tilt_deg)) if d.kind == o.kind == "flame" else 0.0


def same_layout(project: Project, dets: list, zone, hazard: str, tol_m: float = 0.1, tol_deg: float = 2.0) -> bool:
    """Do the detectors that vote for this hazard stand and look the same in the study and in the Detect3D files? The tag may differ."""
    from dataclasses import replace

    from .coverage import zone_detectors_for
    theirs = zone_detectors_for(replace(project, detectors=[replace(d, zone_id="") for d in dets]), zone, hazard)
    mine = list(zone_detectors_for(project, zone, hazard))
    if len(theirs) != len(mine):
        return False
    for d in theirs:
        hit = next((o for o in mine if o.kind == d.kind and _apart(d, o)[0] <= tol_m and _apart(d, o)[1] <= tol_deg), None)
        if hit is None:
            return False
        mine.remove(hit)
    return True


def layout_differences(project: Project, dets: list, tol_m: float = 0.1, tol_deg: float = 2.0) -> list[str]:
    """Detectors of the same name that stand or look elsewhere in Detect3D."""
    mine, out = {d.tag: d for d in project.detectors if d.tag}, []
    for d in dets:
        o = mine.get(d.tag)
        if o is None:
            continue
        far, turned = _apart(d, o)
        if far > tol_m:
            out.append(f"{d.tag} at {d.x:g}, {d.y:g}, {d.z:g} (study {o.x:g}, {o.y:g}, {o.z:g})")
        elif turned > tol_deg:
            out.append(f"{d.tag} aims {d.pan_deg % 360:g} / {d.tilt_deg:g} deg (study {o.pan_deg % 360:g} / {o.tilt_deg:g})")
    return out


def _detector_warnings(s: ImportSummary, project: Project):
    names = [d.tag for d in s.detectors]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        s.warnings.append("Duplicate detector names in the exports: " + ", ".join(dup))
    have = {d.tag for d in project.detectors}
    fams = {d.kind for d in s.detectors}
    if project.detectors:
        new = [d.tag for d in s.detectors if d.tag not in have]
        if new:
            s.warnings.append("Detectors in the exports that are not in the study: " + ", ".join(new)
                              + " - check they are intended (leftover detectors inflate coverage).")
        gone = [d.tag for d in project.detectors if d.kind in fams and d.tag not in set(names)]
        if gone:
            s.warnings.append("Study detectors not found in the exports: " + ", ".join(gone))
    s.moved = layout_differences(project, s.detectors)
    if s.moved:
        s.warnings.append("The layout in Detect3D is not the layout of the study: " + "; ".join(s.moved[:6]) + (f" (+{len(s.moved) - 6})" if len(s.moved) > 6 else "")
                          + ". The coverage belongs to the Detect3D positions: import the layout too, or correct Detect3D and run it again.")
    kinds = {}
    for d in s.detectors:
        kinds[d.kind] = kinds.get(d.kind, 0) + 1
    planned = {d.kind for d in project.detectors}
    for k, n in kinds.items():
        if project.detectors and k not in planned:
            s.warnings.append(f"The exports contain {n} {R.DETECTOR_KINDS.get(k, k).lower()}(s) but the study has "
                              "none of that type - leftover detectors in the Detect3D model?")
    # detectors referenced by targets but absent from layouts
    tnames = {n for t in s.targets for n in t.seen_by + t.not_seen_by}
    if s.detectors and tnames - set(names):
        s.warnings.append("Targets mention detectors absent from the layout exports: "
                          + ", ".join(sorted(tnames - set(names))))


def apply(project: Project, s: ImportSummary, zone_choice: dict | None = None, layout_mode: str = "merge",
          remember_version: bool = True, hazard_choice: dict | None = None) -> dict:
    """Write a scanned import into the project.

    zone_choice: {(hazard, d3d_zone): zone_id} overrides (saved in project.d3d_settings['zone_map']); "" = do not import it.
    hazard_choice: {(hazard, d3d_zone): "gas" | "toxic"} for a Detect3D gas zone that maps toxic gas.
    layout_mode: 'merge' (update by name, add new) | 'replace' (replace detectors of the imported families) | 'skip'.
    """
    st = project.d3d_settings
    if remember_version and s.version:
        st["d3d_version"] = version_str(s.version)
        st.pop("angle_manual", None)
    zm = st.setdefault("zone_map", {})
    for (hz, zname), zid in (zone_choice or {}).items():
        if zid:
            zm[f"{'gas' if hz == 'toxic' else hz}:{zname}"] = zid
    counts = {"detectors": 0, "coverage": 0, "targets": 0}
    # detectors
    if s.detectors and layout_mode != "skip":
        fams = {d.kind for d in s.detectors}
        if layout_mode == "replace":
            project.detectors[:] = [d for d in project.detectors if d.kind not in fams]
        counts["detectors"] = merge_detectors(project, s.detectors)
    # coverage
    zone_choice, hazard_choice = zone_choice or {}, hazard_choice or {}
    from .integrity import store
    for row, zid, src in s.coverage:
        k = (row.hazard, row.zone)
        zid, hz = zone_choice.get(k, zid), hazard_choice.get(k, "")
        if not zid:
            continue
        zrows = s.rows.get((row.zone, "gas" if row.hazard == "toxic" else row.hazard)) or [row]
        res = coverage_to_result(row_for(project, zrows, zid, hz), zid, src, s.version)
        counts["coverage"] += store(project, [res])
        if layout_mode == "skip" and s.detectors:   # calculated with other positions than those of the study: kept, but not as a current result
            if not same_layout(project, s.detectors, project.zone(zid), res.hazard):
                res.sig = "other-layout"
                counts["other_layout"] = counts.get("other_layout", 0) + 1
    # targets (replace same family)
    if s.targets:
        fams = {t.family for t in s.targets}
        project.d3d_targets[:] = [t for t in project.d3d_targets if t.family not in fams] + list(s.targets)
        counts["targets"] = len(s.targets)
    return counts


def merge_detectors(project: Project, dets: list, keep_optics: bool = True) -> int:
    """Update by tag, add the new ones: the same table read twice must not double the votes."""
    idx = {d.tag: i for i, d in enumerate(project.detectors) if d.tag}
    for d in dets:
        if d.tag in idx:
            old = project.detectors[idx[d.tag]]
            d.id, d.zone_id, d.existing = old.id, d.zone_id or old.zone_id, old.existing or d.existing
            if keep_optics and d.kind == "flame" and old.kind == "flame" and old.range_m:
                d.model = old.model if old.model in R.FLAME_DETECTOR_LIBRARY else d.model
                d.range_m, d.hfov, d.vfov, d.edge_factor = old.range_m, old.hfov, old.vfov, old.edge_factor
            project.detectors[idx[d.tag]] = d
        else:
            d.zone_id = d.zone_id or _zone_containing(project, d)
            project.detectors.append(d)
            if d.tag:
                idx[d.tag] = len(project.detectors) - 1
    return len(dets)


def _zone_containing(project: Project, d: Detector) -> str:
    hz = {"flame": "fire", "point_gas": "gas", "opgd": "gas", "toxic": "toxic"}.get(d.kind, "fire")
    cands = [z for z in project.zones if z.x0 - 1 <= d.x <= z.x1 + 1 and z.y0 - 1 <= d.y <= z.y1 + 1]
    best = next((z for z in cands if z.covers(hz) and z.hazards != "all"), None) or \
        next((z for z in cands if z.covers(hz)), None)
    return best.id if best else ""


def targets_summary(targets: list[TargetResult]) -> tuple[int, int]:
    """(targets seen by at least one detector, total targets)."""
    return sum(1 for t in targets if t.n_seen > 0), len(targets)
