"""Project data model (serialised to a single .fgs JSON file)."""
from __future__ import annotations

import json
import math
import os
import uuid
from dataclasses import asdict, dataclass, field, fields
from typing import Optional


def _uid() -> str:
    return uuid.uuid4().hex[:8]


REPAIRED: list = []          # what the last project that was read had to have replaced
CHOICES = {"occupancy": ("rare", "moderate", "high"), "ignition": ("low", "average", "moderate", "high"), "congestion": ("low", "medium", "high")}


def _from_dict(cls, d: dict):
    """The record with what is stored in the file. A figure that is none (text, null, not a number) becomes the default of its field
    and is named in REPAIRED, so that the engineer hears about it."""
    kw = {}
    for f in fields(cls):
        if f.name not in (d or {}):
            continue
        v, t = d[f.name], str(f.type).replace(" ", "")
        if t in ("float", "int", "float|None", "int|None") and not (v is None and t.endswith("None")):
            try:
                v = float(v) if isinstance(v, str) else v
                bad = v is None or not math.isfinite(v)
            except (TypeError, ValueError):
                bad = True
            if bad:
                REPAIRED.append(f"{d.get('tag') or d.get('name') or cls.__name__}: {f.name} = {d[f.name]!r}"[:90])
                continue
            v = int(v) if t.startswith("int") and not isinstance(v, bool) else v
        elif f.name in CHOICES and v not in CHOICES[f.name]:
            REPAIRED.append(f"{d.get('tag') or d.get('name') or cls.__name__}: {f.name} = {v!r}"[:90])
            continue
        kw[f.name] = v
    return cls(**kw)


@dataclass
class ProjectInfo:
    name: str = "New F&G Mapping Study"
    facility: str = ""
    unit: str = ""
    client: str = ""
    doc_no: str = ""
    revision: str = "A"
    prepared_by: str = ""
    checked_by: str = ""
    approved_by: str = ""
    phase: str = "feed"  # feed | detailed | existing
    location: str = "onshore"  # onshore | offshore
    manned: str = "manned"  # manned | unmanned
    ambient_c: float = 25.0  # a liquid kept below its boiling point counts as gas when this is above that point (ISA Fig. A.3)
    inputs_available: dict = field(default_factory=dict)  # key -> bool
    notes: str = ""


@dataclass
class Philosophy:
    fire_philosophy: str = "incipient"  # incipient | developed
    gas_philosophy: str = "accumulation"  # release | accumulation
    fire_basis: str = "sources"  # where a fire is looked for: sources (leak sources and equipment) | all (welded pipe too); core.coverage.release_wanted
    toxic_philosophy: str = "release"  # release | perimeter
    gas_method: str = "volumetric"  # prescriptive | volumetric | scenario
    fire_method: str = "geometric"
    alarm_voting: str = "1ooN"
    action_voting: str = "2ooN"
    coverage_basis: str = "action"  # which voting the target applies to: alarm | action
    # alarm_only: no automatic executive action (operator confirms, e.g. CCTV + remote isolation) -> 1ooN targets
    # auto_action: confirmed detection (2ooN) trips ESD / deluge;  mixed: per hazard (fire/gas actions text)
    action_mode: str = "auto_action"
    point_alarm_pct: float = 25.0
    point_action_pct: float = 60.0
    opgd_alarm_lelm: float = 1.25
    opgd_action_lelm: float = 3.0
    toxic_alarm_ppm: float = 10.0
    toxic_action_ppm: float = 50.0
    zone_voting: str = "any"  # any: every detector that covers a point counts | own: only the detectors of the zone
    graded_buffer_m: float = 2.0  # EGPC 8.2.2.1: extend >= 2 m around major equipment
    # flame detectors: how far beyond the range at the manufacturer's test fire a larger fire may be counted. 1 = never further;
    # more only with the test report that shows it (flame_range_ref), see design_basis.range_cap
    flame_range_max: float = 1.0
    flame_range_ref: str = ""
    flame_model: str = ""      # flame detector of the study, "" = refdata.DEFAULT_FLAME
    apply_egpc_relaxation: bool = True  # EGPC 8.5: A*/A acceptable at >= 80 %
    fire_actions: str = "Alarm, ESD, depressurisation, deluge"
    gas_actions: str = "Alarm, ESD/isolation, de-energise non-Ex equipment"
    toxic_actions: str = "Alarm, evacuation/shelter, ESD"
    notes: str = ""
    wind: dict = field(default_factory=dict)  # {"rose": {"NW": 40, ...} % from, "calm": %, "north": deg, "use": place|target|off, "ref": ""}: core.wind
    # is toxic gas part of this study? None = not said: yes as soon as the study holds something toxic (Project.toxic_on)
    toxic_gas: Optional[bool] = None

    def basis(self) -> str:
        """'alarm' or 'action': which voting the coverage targets are measured on."""
        return "alarm" if self.action_mode == "alarm_only" else self.coverage_basis

    def target_voting(self) -> str:
        return self.action_voting if self.basis() == "action" else self.alarm_voting

    def two_oo_n(self) -> bool:
        return self.target_voting().startswith("2")


@dataclass
class Stream:
    """A fluid of the study with its process data (see ``streams``): the first one is the main fluid of the site."""
    id: str = field(default_factory=_uid)
    name: str = ""
    fluid: str = ""  # "" = not chosen yet
    pressure_psig: float = 0.0
    temp_c: float = 30.0
    flash_point_c: Optional[float] = None
    nbp_c: Optional[float] = None
    h2s_ppm: float = 0.0
    tox_gas: str = "H2S"


@dataclass
class Equipment:
    id: str = field(default_factory=_uid)
    tag: str = ""
    zone_id: str = ""
    eq_type: str = "Centrifugal pump"
    phase: str = "auto"  # auto | stable_liquid | volatile_liquid | gas
    temp_c: float = 40.0
    flash_point_c: Optional[float] = None
    nbp_c: Optional[float] = None
    pressure_psig: float = 100.0
    h2s_ppm: float = 0.0  # concentration of the toxic component ``tox_gas`` in the stream, ppm v/v
    tox_gas: str = "H2S"  # H2S | NH3 | Cl2 | SO2 | CO | ...: the bands of EGPC step 6 are read at the H2S equivalent
    fluid: str = "Methane"
    # geometry (plan rectangle, metres, plant coordinates)
    x: float = 0.0
    y: float = 0.0
    length: float = 3.0
    width: float = 2.0
    height: float = 2.0
    elevation: float = 0.0
    notes: str = ""
    # False = footprint only (e.g. a piping area used for hazard ranking): not a solid obstruction
    solid: bool = True
    # process data come from this stream: "" = the main one, None = all values are its own; ``own`` = the ones typed here
    stream: Optional[str] = None
    own: list = field(default_factory=list)


@dataclass
class Zone:
    id: str = field(default_factory=_uid)
    name: str = "Zone-01"
    description: str = ""
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 30.0
    y1: float = 30.0
    floor_z: float = 0.0
    ceiling_z: float = 6.0
    occupancy: str = "moderate"
    ignition: str = "average"
    congestion: str = "medium"
    indoor: bool = False
    # overrides (None = derived)
    fire_rho_kw: Optional[float] = None
    gas_cloud_m: Optional[float] = None
    toxic_cloud_m: Optional[float] = None
    grade_override: dict = field(default_factory=dict)  # hazard -> grade
    # Detect3D-style zone typing: "all" | "fire" | "gas" | "toxic" (Fire Mapping Only / Gas Mapping Only ...)
    hazards: str = "all"
    # graded volume: "equipment" = equipment + buffer (EGPC 8.2.2.1); "zone" = whole zone box minus null-zones
    graded_mode: str = "equipment"
    buffer_m: Optional[float] = None       # graded distance round the equipment of this zone (None = the one of the study)
    escape: str = ""                       # how long people need to get out, when it is worse than the occupancy says (keys of OCCUPANCY; ISA A.2)
    optical: float = 1.0                   # share of the range of flame detectors left in the fog, dust or sun of this place (ISA B.2.2)
    optical_note: str = ""                 # why
    cut_empty: bool = False                # the empty places of the zone are null zones that follow its size and what stands in it

    def covers(self, hazard: str) -> bool:
        return self.hazards in ("all", "", None) or self.hazards == hazard


@dataclass
class NullZone:
    """Volume excluded from a parent zone (no leak sources / not credible), as Detect3D Null-Zone."""
    id: str = field(default_factory=_uid)
    name: str = "Null-zone"
    parent_id: str = ""
    x0: float = 0.0
    y0: float = 0.0
    z0: float = 0.0
    x1: float = 1.0
    y1: float = 1.0
    z1: float = 1.0
    reason: str = "No leak sources inside this volume"

    def contains(self, x, y, z) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1 and self.z0 <= z <= self.z1


@dataclass
class LeakSource:
    """Potential release point confirmed by the engineer (flange, small-bore connection, closure, seal...)."""
    id: str = field(default_factory=_uid)
    tag: str = ""
    kind: str = "flange"  # flange | valve | small_bore | closure | seal | vent | drain | instrument | other
    description: str = ""
    x: float = 0.0
    y: float = 0.0
    z: float = 1.0
    fluid: str = ""
    zone_id: str = ""
    confirmed: bool = True
    parent: str = ""      # name of the asset it belongs to
    cone: dict = field(default_factory=dict)  # Detect3D target cone {r1, r2, h} in metres; {} = the standard 1 ft2 pool fire
    stream: str = ""      # another fluid of the study than the main one
    aim: Optional[float] = None    # plan direction the gas leaves in (0 = +X, 90 = +Y): a vent, a drain, a closure; None = to all sides, as from a flange
    rate: float = 1.0     # how often it leaks compared with the other sources


@dataclass
class PipeRun:
    """Straight pipe segment of the 3D obstruction model (local metres, centre line)."""
    id: str = field(default_factory=_uid)
    name: str = ""
    x1: float = 0.0
    y1: float = 0.0
    z1: float = 1.0
    x2: float = 1.0
    y2: float = 0.0
    z2: float = 1.0
    od: float = 0.3239
    nps: str = '12"'
    include: bool = True
    source: str = ""  # e.g. "detected", "user", elevation text used
    stream: str = ""  # another fluid of the study than the main one


@dataclass
class Fitting:
    """Valve / fitting / actuator body as a box (local metres)."""
    id: str = field(default_factory=_uid)
    name: str = ""
    kind: str = "valve"  # valve | tee | fitting | actuator | other
    x: float = 0.0
    y: float = 0.0
    z: float = 1.0
    lx: float = 0.6
    ly: float = 0.5
    lz: float = 0.5
    include: bool = True
    # real shape inside the box, as in ``Obstacle`` (it follows when the fitting is moved / resized)
    shape: str = "box"
    rings: list = field(default_factory=list)
    blocks: bool = True
    asset: dict = field(default_factory=dict)
    stream: str = ""

    def body(self) -> "Obstacle":
        """The same thing as an obstacle, for everything that works with real shapes."""
        return Obstacle(id=self.id, name=self.name, x=self.x - self.lx / 2, y=self.y - self.ly / 2, length=self.lx, width=self.ly,
                        z0=self.z - self.lz / 2, z1=self.z + self.lz / 2, shape=self.shape, rings=self.rings, blocks=self.blocks, asset=self.asset)


@dataclass
class Fluid:
    """User-defined fluid (merged with the built-in library)."""
    name: str = "New fluid"
    mw: float = 16.0
    lel_pct: float = 5.0
    idlh_ppm: Optional[float] = None
    toxic: bool = False
    ir_detectable: bool = True
    cold_dense: bool = False  # released as a cold liquid: dense cloud first, then lighter than air


@dataclass
class Detector:
    id: str = field(default_factory=_uid)
    tag: str = ""
    kind: str = "flame"  # flame | point_gas | opgd | toxic
    model: str = "Multi-spectrum IR (IR3)"
    zone_id: str = ""
    x: float = 0.0
    y: float = 0.0
    z: float = 3.0
    pan_deg: float = 0.0  # plan direction, degrees CCW from +X (east)
    tilt_deg: float = -30.0  # negative = looking down
    # flame-specific
    range_m: float = 65.0  # on-axis range at BASELINE_FIRE_KW
    hfov: float = 90.0
    vfov: float = 90.0
    edge_factor: float = 0.5
    # OPGD receiver
    x2: float = 0.0
    y2: float = 0.0
    z2: float = 3.0
    existing: bool = False
    locked: bool = False   # the automatic layout never moves or replaces it
    support: str = ""      # what it stands on in 3D: "" (automatic) | pole | bracket | ceiling | none
    notes: str = ""
    # fields carried from / to Detect3D layout exports
    group: str = ""
    comments: str = ""
    alarm_low: Optional[float] = None
    alarm_high: Optional[float] = None
    alarm_unit: str = ""


@dataclass
class Obstacle:
    id: str = field(default_factory=_uid)
    name: str = ""
    x: float = 0.0
    y: float = 0.0
    length: float = 2.0
    width: float = 2.0
    z0: float = 0.0
    z1: float = 3.0
    # real shape inside the box (fractions 0..1 of the box, so it follows when the box is moved / resized);
    # shape "box" and no rings = old projects: the box itself
    shape: str = "box"  # box | prism (rings) | sphere (inscribed) | tube (axis + r) | asset (recipe, see occlusion)
    rings: list = field(default_factory=list)  # prism: [outline, hole, ...] each [[fx, fy], ...]
    axis: list = field(default_factory=list)   # tube: [[fx, fy, fz], [fx, fy, fz]]
    r: float = 0.0                             # tube: outside radius (m)
    blocks: bool = True                        # False: open item (grating, fence) - does not stop the detector view
    asset: dict = field(default_factory=dict)  # library asset: its recipe; the box is around what blocks the view


@dataclass
class Detect3DResult:
    """Coverage result imported from Detect3D (or entered manually)."""
    zone_id: str = ""
    hazard: str = "fire"  # fire | gas | toxic
    cov_0: Optional[float] = None
    cov_1: Optional[float] = None
    cov_2plus: Optional[float] = None
    source_file: str = ""
    method: str = "geographic"  # geographic | scenario
    notes: str = ""
    cov_3plus: Optional[float] = None
    d3d_zone: str = ""  # zone name as written in the Detect3D export
    grade: str = ""  # risk-grade row the values were taken from ("" = zone total row)
    d3d_version: str = ""
    sig: str = ""  # fingerprint of the study the result belongs to (core.integrity)

    def one_oo_n(self) -> Optional[float]:
        if self.cov_1 is not None and self.cov_2plus is not None:
            return self.cov_1 + self.cov_2plus
        if self.cov_0 is not None:
            return 1.0 - self.cov_0
        return None


@dataclass
class Scenario:
    id: str = field(default_factory=_uid)
    zone_id: str = ""
    name: str = ""
    frequency: float = 1e-3  # per year
    weight: float = 1.0  # conditional probability (e.g. wind direction)
    detected_1oon: bool = False
    detected_2oon: bool = False
    hazard: str = ""  # gas | toxic; "" = flammable gas where the zone grades it, else toxic
    sig: str = ""  # the layout the two answers belong to (integrity.fingerprint), written by isa_check.stamp_scenarios


@dataclass
class EffectivenessCase:
    id: str = field(default_factory=_uid)
    zone_id: str = ""
    hazard: str = "gas"
    function_type: str = "mitigative"  # preventive | mitigative
    unmitigated_freq: float = 1e-3
    tolerable_freq: float = 1e-4
    coverage: float = 0.9
    use_mapping_coverage: bool = True
    sensor_ldu: float = 2.0e-6
    sensor_ti_h: float = 8760.0
    logic_pfd: float = 4.4e-4
    final_ldu: float = 1.4e-6
    final_ti_h: float = 8760.0
    mitigation_eff: float = 0.95
    mitigation_basis: str = ""
    mitigation_cat: str = ""       # ISA Annex C: "1" isolation | "2" active suppression | "3" evacuation or shelter
    mitigation_ref: str = ""       # what confirms the value: test, drill record, study
    coverage_ref: str = ""         # source of a typed coverage
    availability_ref: str = ""     # what confirms the availability: prior use, standard, SIL calculation
    # where the frequency comes from; with ``f_leak`` it is calculated: leak frequency x sources x ignition x presence
    consequence: str = ""
    freq_basis: str = ""
    f_leak: Optional[float] = None
    f_sources: Optional[float] = None
    f_ignition: Optional[float] = None
    f_presence: Optional[float] = None
    # response time in seconds: from the start of the hazard to the end of the action, against what is allowed
    t_detect: Optional[float] = None
    t_logic: Optional[float] = None
    t_final: Optional[float] = None
    t_action: Optional[float] = None
    t_allowed: Optional[float] = None
    trip_mode: str = "de_energise"  # de_energise | energise (then power, wiring and utilities count too: support_pfd)
    support_pfd: float = 0.0
    shared_with: str = ""          # equipment shared with the control system or a SIF, "none" when there is none

    def frequency(self) -> float:
        """Per year, without the system: built up from its parts when the leak frequency is given."""
        if not self.f_leak or self.f_leak <= 0:
            return self.unmitigated_freq
        f = self.f_leak
        for v in (self.f_sources, self.f_ignition, self.f_presence):
            f *= 1.0 if v is None else v
        return f

    def response_known(self) -> bool:
        return None not in (self.t_detect, self.t_logic, self.t_final, self.t_action) and bool(self.t_allowed)

    def response_s(self) -> Optional[float]:
        """Sum of the parts that are given."""
        t = [v for v in (self.t_detect, self.t_logic, self.t_final, self.t_action) if v is not None]
        return sum(t) if t else None


@dataclass
class TargetResult:
    """One Detect3D target (e.g. a cone at a leak source) and which detectors can see it."""
    id: str = field(default_factory=_uid)
    name: str = ""
    family: str = "flame"  # flame | gas
    seen_by: list = field(default_factory=list)  # detector names that returned YES
    not_seen_by: list = field(default_factory=list)  # detector names that returned NO
    source_file: str = ""

    @property
    def n_seen(self) -> int:
        return len(self.seen_by)


@dataclass
class UserDecision:
    id: str = field(default_factory=_uid)
    zone: str = ""
    topic: str = ""
    choice: str = ""
    why: str = ""
    ref: str = "Engineering judgement"


@dataclass
class Project:
    info: ProjectInfo = field(default_factory=ProjectInfo)
    philosophy: Philosophy = field(default_factory=Philosophy)
    zones: list = field(default_factory=list)
    equipment: list = field(default_factory=list)
    detectors: list = field(default_factory=list)
    obstacles: list = field(default_factory=list)
    d3d_results: list = field(default_factory=list)
    d3d_targets: list = field(default_factory=list)  # TargetResult entries
    null_zones: list = field(default_factory=list)  # NullZone entries
    leak_sources: list = field(default_factory=list)  # LeakSource entries
    fluids: list = field(default_factory=list)  # Fluid entries (project-specific additions)
    library: dict = field(default_factory=dict)  # own equipment types, detector models, toxic gases (refdata.use_own)
    streams: list = field(default_factory=list)  # Stream entries: the main fluid of the study first
    cad: dict = field(default_factory=dict)  # CadSettings (source DXF, units, window, origin, rotation)
    pipe_runs: list = field(default_factory=list)  # PipeRun entries (3D model)
    fittings: list = field(default_factory=list)  # Fitting entries (3D model)
    scenarios: list = field(default_factory=list)
    effectiveness: list = field(default_factory=list)
    assumptions: list = field(default_factory=list)
    decisions: list = field(default_factory=list)  # UserDecision entries
    background: dict = field(default_factory=dict)  # plot image: path, x0, y0, x1, y1
    grid_res_m: float = 1.0
    d3d_settings: dict = field(default_factory=dict)
    isa: dict = field(default_factory=dict)  # what the engineer confirmed of ISA-TR84.00.07: key of isa_check.ITEMS -> reference

    # ------------------------------------------------------------------ helpers
    def zone(self, zid: str) -> Optional[Zone]:
        return next((z for z in self.zones if z.id == zid), None)

    def toxic_data(self) -> bool:
        """The study holds toxic data: a toxic component, a toxic zone or a toxic gas detector."""
        return any(e.h2s_ppm > 0 for e in self.equipment + self.streams) or any(z.hazards == "toxic" for z in self.zones) or \
            any(d.kind == "toxic" for d in self.detectors)

    def toxic_on(self) -> bool:
        """Is toxic gas part of the study? The engineer's yes / no; when nothing was said, whether there is toxic data."""
        t = self.philosophy.toxic_gas
        return self.toxic_data() if t is None else bool(t)

    def zone_equipment(self, zid: str, hazard: str = "") -> list:
        """Equipment assigned to the zone, and all other equipment in its footprint: zones over the same ground share it. Only
        between decks it stays apart: where a zone has equipment at its own level, what stands wholly above or below it counts
        only when no other zone maps it for this hazard. Without ``hazard``: for any hazard of the zone."""
        z = self.zone(zid)
        if not z:
            return [e for e in self.equipment if e.zone_id == zid]
        want = [hazard] if hazard else [h for h in ("fire", "gas", "toxic") if z.covers(h)]
        mapped = {q.id for q in self.zones if all(q.covers(h) for h in want)}       # zones that map all of it themselves
        here = [e for e in self.equipment if e.zone_id == zid or
                z.x0 <= e.x + e.length / 2 <= z.x1 and z.y0 <= e.y + e.width / 2 <= z.y1]
        deck = any(z.floor_z - .5 <= e.elevation < z.ceiling_z for e in here)
        return [e for e in here if not deck or e.zone_id == zid or e.zone_id not in mapped or
                e.elevation < z.ceiling_z and e.elevation + e.height > z.floor_z]

    def zone_leak_sources(self, zid: str) -> list:
        z = self.zone(zid)
        if not z:
            return []
        return [s for s in self.leak_sources if s.confirmed and
                (s.zone_id == zid or (z.x0 <= s.x <= z.x1 and z.y0 <= s.y <= z.y1))]

    def zone_null_zones(self, zid: str) -> list:
        return [n for n in self.null_zones if n.parent_id == zid]

    def zone_detectors(self, zid: str, kinds=None) -> list:
        return [d for d in self.detectors
                if d.zone_id == zid and (kinds is None or d.kind in kinds)]

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        p = cls()
        REPAIRED.clear()
        p.info = _from_dict(ProjectInfo, d.get("info"))
        p.philosophy = _from_dict(Philosophy, d.get("philosophy"))
        if "fire_basis" not in (d.get("philosophy") or {}) and (d.get("zones") or d.get("equipment")):
            p.philosophy.fire_basis = "all"                # made before there was a choice: its figures stay until the engineer changes it
        p.zones = [_from_dict(Zone, x) for x in d.get("zones", [])]
        p.equipment = [_from_dict(Equipment, x) for x in d.get("equipment", [])]
        p.detectors = [_from_dict(Detector, x) for x in d.get("detectors", [])]
        p.obstacles = [_from_dict(Obstacle, x) for x in d.get("obstacles", [])]
        p.d3d_results = [_from_dict(Detect3DResult, x) for x in d.get("d3d_results", [])]
        p.d3d_targets = [_from_dict(TargetResult, x) for x in d.get("d3d_targets", [])]
        p.null_zones = [_from_dict(NullZone, x) for x in d.get("null_zones", [])]
        p.leak_sources = [_from_dict(LeakSource, x) for x in d.get("leak_sources", [])]
        p.fluids = [_from_dict(Fluid, x) for x in d.get("fluids", [])]
        p.library = dict(d.get("library") or {})
        if p.library:
            from .refdata import use_own
            use_own(p.library, keep=True)
        p.cad = dict(d.get("cad", {}))
        p.pipe_runs = [_from_dict(PipeRun, x) for x in d.get("pipe_runs", [])]
        p.fittings = [_from_dict(Fitting, x) for x in d.get("fittings", [])]
        p.scenarios = [_from_dict(Scenario, x) for x in d.get("scenarios", [])]
        p.effectiveness = [_from_dict(EffectivenessCase, x) for x in d.get("effectiveness", [])]
        p.assumptions = list(d.get("assumptions", []))
        p.decisions = [_from_dict(UserDecision, x) for x in d.get("decisions", [])]
        p.background = dict(d.get("background", {}))
        p.grid_res_m = float(d.get("grid_res_m", 1.0))
        p.d3d_settings = dict(d.get("d3d_settings", {}))
        p.isa = {str(k): str(v) for k, v in dict(d.get("isa") or {}).items()}
        p.streams = [_from_dict(Stream, x) for x in d.get("streams", [])]
        if "flame_range_max" not in (d.get("philosophy") or {}) and any(x.kind == "flame" for x in p.detectors):
            p.d3d_settings["range_changed"] = True         # said in the basis until the engineer has seen it: its coverage was made without a limit
        p.repaired = list(REPAIRED)
        if "streams" not in d and p.equipment:   # an older study: nothing is added to it on its own
            from .streams import infer
            infer(p)
            p.d3d_settings.setdefault("auto_piping", False)
        return p

    def save(self, path: str) -> None:
        """Written beside the old file first: when something goes wrong half way, the study on disk is still the last good one."""
        data = json.dumps({"format": "fgsuite-project", "version": 1, **self.to_dict()}, ensure_ascii=False, indent=2).encode("utf-8")
        tmp = f"{path}.{os.getpid()}.tmp"
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    @classmethod
    def load(cls, path: str) -> "Project":
        with open(path, "rb") as fh:
            raw = fh.read()
        try:
            d = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(d, dict):
                raise ValueError("no study in it")
            p = cls.from_dict(d)
            if p.repaired:                             # said in the list of assumptions: the file on disk is replaced at the next save
                p.assumptions.append("The study file held values that are no figures; the usual ones were taken, check them: " + ", ".join(p.repaired[:12]))
            return p
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            n = os.path.basename(path)
            err = ValueError(f"{n} is damaged or is not an F&G study, so it was not opened. The study that is open stays as it is; the last "
                             "automatic copy is _autosave.fgs in the work folder.")
            err.ar = f"{n} تالف أو مش ملف دراسة، فما اتفتحش. الدراسة المفتوحة زي ما هي، وآخر نسخة تلقائية اسمها _autosave.fgs في فولدر الشغل."
            raise err from e
