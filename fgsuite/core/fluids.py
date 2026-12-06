"""Fluid properties (built-in library + project fluids) and the gas-buoyancy rules that follow from them."""
from __future__ import annotations

from dataclasses import dataclass

AIR_MW = 28.96
HEAVY_RD = 1.10  # relative density above which a release is treated as heavier than air
LIGHT_RD = 0.90  # below which it is treated as lighter than air


@dataclass
class FluidProps:
    name: str
    mw: float
    lel_pct: float | None
    idlh_ppm: float | None
    toxic: bool
    ir_detectable: bool
    note: str = ""

    @property
    def rel_density(self) -> float:
        return self.mw / AIR_MW

    @property
    def buoyancy(self) -> str:
        rd = self.rel_density
        return "heavy" if rd > HEAVY_RD else ("light" if rd < LIGHT_RD else "neutral")


# name: (MW, LEL %v/v, IDLH ppm, toxic, IR-detectable, note)
BUILTIN = {
    "Methane": (16.04, 5.0, None, False, True, ""),
    "Natural gas": (18.5, 4.4, None, False, True, "Typical sales gas"),
    "Ethane": (30.07, 3.0, None, False, True, ""),
    "Ethylene": (28.05, 2.7, None, False, True, ""),
    "Propane": (44.10, 2.1, None, False, True, ""),
    "Propylene": (42.08, 2.0, None, False, True, ""),
    "LPG": (50.0, 1.9, None, False, True, "Propane/butane mixture"),
    "Butane": (58.12, 1.8, None, False, True, ""),
    "Condensate": (90.0, 1.1, None, False, True, "Vapour of light condensate"),
    "Crude oil": (100.0, 1.0, None, False, True, "Vapour from volatile crude"),
    "Gasoline vapour": (100.0, 1.4, None, False, True, ""),
    "Hydrogen": (2.016, 4.0, None, False, False, "IR detectors cannot detect hydrogen (EGPC A.3)"),
    "Benzene": (78.11, 1.2, 500.0, True, False, "Not detected by standard IR LOS (EGPC A.1)"),
    "H2S": (34.08, 4.0, 100.0, True, False, "Toxic; electrochemical / MOS detectors"),
    "NH3": (17.03, 15.0, 300.0, True, False, "Toxic, lighter than air"),
    "Cl2": (70.90, None, 10.0, True, False, "Toxic, heavier than air"),
    "CO": (28.01, 12.5, 1200.0, True, False, "Toxic, neutral buoyancy"),
    "SO2": (64.07, None, 100.0, True, False, "Toxic, heavier than air"),
}


def get(project, name: str) -> FluidProps | None:
    for f in getattr(project, "fluids", []) or []:
        if f.name.strip().lower() == (name or "").strip().lower():
            return FluidProps(f.name, f.mw, f.lel_pct, f.idlh_ppm, f.toxic, f.ir_detectable, "project fluid")
    for k, v in BUILTIN.items():
        if k.lower() == (name or "").strip().lower():
            return FluidProps(k, *v)
    return None


def names(project) -> list:
    return list(BUILTIN) + [f.name for f in getattr(project, "fluids", []) or [] if f.name not in BUILTIN]


def zone_fluids(project, zone) -> list[FluidProps]:
    out, seen = [], set()
    for n in [e.fluid for e in project.zone_equipment(zone.id)] + [s.fluid for s in project.zone_leak_sources(zone.id)]:
        fp = get(project, n) if n else None
        if fp and fp.name not in seen:
            seen.add(fp.name)
            out.append(fp)
    return out
